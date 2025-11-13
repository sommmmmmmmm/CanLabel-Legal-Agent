"""
Autonomous FDA Label Validator with Tool Annotation
LLM이 필요한 tool을 자동으로 선택하고 호출하는 자율 검증 에이전트

특징:
1. OpenAI Function Calling (Tool Annotation) 사용
2. ReAct (Reasoning + Acting) 패턴
3. output_errors_sample 형식으로 출력 (answer 필드 포함)
"""

import os
import sys
import json
from typing import Dict, List, Any, Optional
from pathlib import Path
from datetime import datetime
from dotenv import load_dotenv

# 프로젝트 루트를 Python 경로에 추가
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

load_dotenv()

from openai import OpenAI

# Tool implementations
from tools.unit_conversion import UnitConversionAgent
from tools.required_nutrients_checker import RequiredNutrientsChecker
from tools.nutrition_calculation import NutritionCalculationValidator
from tools.added_sugars_breakdown import AddedSugarsBreakdown
from tools.dictionary_loader import DictionaryLoader


class AutonomousValidatorAgent:
    """
    자율 검증 에이전트
    
    LLM이 label을 분석하고 필요한 tool을 선택해서 호출
    output_errors_sample 형식으로 결과 생성 (answer 포함)
    """
    
    # Tool definitions (OpenAI Function Calling format)
    TOOLS = [
        {
            "type": "function",
            "function": {
                "name": "dictionary_lookup",
                "description": """Check if a term exists in FDA-approved dictionary extracted from official PDF documents. 
Use this to validate ingredient names, allergen names, or nutrient names.""",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "term": {
                            "type": "string",
                            "description": "The term to look up (e.g., 'Carbonated Water', 'Total Fat')"
                        },
                        "category": {
                            "type": "string",
                            "enum": ["ingredient", "allergen", "nutrient"],
                            "description": "Category of the term"
                        }
                    },
                    "required": ["term", "category"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "convert_units",
                "description": """Convert Korean units to FDA standard US units. Use this when you detect non-US units.
Examples: ml → fl oz, g → oz, kcal → calories""",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "value": {"type": "number", "description": "Numeric value to convert"},
                        "from_unit": {"type": "string", "description": "Source unit (e.g., 'ml', 'g')"},
                        "to_unit": {"type": "string", "description": "Target unit (e.g., 'fl oz', 'oz')"}
                    },
                    "required": ["value", "from_unit", "to_unit"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "check_required_nutrients",
                "description": """Verify that all 15 FDA-required nutrients are present in Nutrition Facts.
Required: Calories, Total Fat, Saturated Fat, Trans Fat, Cholesterol, Sodium, 
Total Carbohydrate, Dietary Fiber, Total Sugars, Added Sugars, Protein, 
Vitamin D, Calcium, Iron, Potassium (21 CFR 101.9)""",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "nutrients": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "List of nutrient names found in the label"
                        }
                    },
                    "required": ["nutrients"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "calculate_nutrition",
                "description": """Validate nutrition calculations using the 4/4/9 rule (carbs/protein/fat calories).
Also check %DV, rounding rules, and zero-display rules.""",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "calories": {"type": "number"},
                        "total_fat_g": {"type": "number"},
                        "carbs_g": {"type": "number"},
                        "protein_g": {"type": "number"}
                    },
                    "required": ["calories", "total_fat_g", "carbs_g", "protein_g"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "check_added_sugars_format",
                "description": """Verify Added Sugars formatting per FDA regulations.
Required format: 'Includes Xg Added Sugars (Y%)'
Must be indented under Total Sugars.""",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "added_sugars_text": {"type": "string", "description": "The added sugars text from label"}
                    },
                    "required": ["added_sugars_text"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "rag_lookup",
                "description": """Search FDA legal documents using RAG (Retrieval Augmented Generation).
Use ChromaDB vector database to find relevant CFR regulations and guidance documents.
Use this when you need legal basis for a validation decision or to verify specific FDA requirements.""",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "Search query (e.g., 'What are the requirements for flavor labeling?', 'Is parenthetical flavor descriptor allowed?')"
                        },
                        "cfr_number": {
                            "type": "string",
                            "description": "Optional: Specific CFR section to search (e.g., '21 CFR 101.22')"
                        }
                    },
                    "required": ["query"]
                }
            }
        }
    ]
    
    def __init__(
        self,
        model: str = "gpt-4o-mini",
        max_iterations: int = 10,
        use_rag: bool = True
    ):
        """
        Args:
            model: OpenAI model to use
            max_iterations: Maximum ReAct loop iterations
            use_rag: Whether to use RAG for legal references
        """
        self.client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        self.model = model
        self.max_iterations = max_iterations
        self.use_rag = use_rag
        
        # Tool instances 초기화
        self.dictionary = self._init_dictionary()
        self.unit_converter = UnitConversionAgent()
        self.nutrient_checker = RequiredNutrientsChecker()
        self.calc_validator = NutritionCalculationValidator()
        self.sugar_breakdown = AddedSugarsBreakdown()
        
        # RAG agent 초기화 (선택적)
        self.rag_agent = None
        if self.use_rag:
            try:
                # legal_reference_agent는 individual-agent 폴더에 있음
                import sys
                from pathlib import Path
                individual_agent_path = Path(__file__).parent / "individual-agent"
                if str(individual_agent_path) not in sys.path:
                    sys.path.insert(0, str(individual_agent_path))
                
                from legal_reference_agent import HTMLRAGValidator
                self.rag_agent = HTMLRAGValidator(chromadb_path="data/chromadb")
                print("✅ RAG 시스템 활성화\n")
            except Exception as e:
                print(f"⚠️ RAG 초기화 실패: {e}")
                print("   RAG tool 비활성화\n")
                self.use_rag = False
        
        # Conversation history
        self.messages = []
        self.tool_calls_log = []
        self.errors = []  # output_errors_sample 형식
    
    def _init_dictionary(self) -> Dict:
        """Dictionary loader 초기화"""
        try:
            loader = DictionaryLoader(
                data_dir="data",
                cache_dir="data/cache"
            )
            dict_data = loader.load_dictionary_from_pdfs(use_cache=True)
            
            # Set을 list로 변환
            return {
                "ingredients": list(dict_data.get("ingredients", set())),
                "allergens": list(dict_data.get("allergens", set())),
                "nutrition_terms": list(dict_data.get("nutrition_terms", set()))
            }
        except Exception as e:
            print(f"⚠️ Dictionary load failed: {e}")
            return {"ingredients": [], "allergens": [], "nutrition_terms": []}
    
    def validate_label(
        self, 
        label_data: Dict[str, Any],
        html_file: str = "unknown.html"
    ) -> Dict[str, Any]:
        """
        Label 검증 (자율적으로 tool 선택)
        
        Args:
            label_data: 파싱된 label 데이터
            html_file: 원본 HTML 파일명
        
        Returns:
            output_errors_sample 형식 (answer 포함)
        """
        print("🤖 Autonomous Validation Agent 시작...\n")
        
        # Initial system prompt
        system_prompt = self._create_system_prompt()
        
        # Initial user message
        user_message = self._create_user_message(label_data)
        
        self.messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message}
        ]
        
        # ReAct Loop
        iteration = 0
        while iteration < self.max_iterations:
            iteration += 1
            print(f"\n{'='*60}")
            print(f"🔄 Iteration {iteration}/{self.max_iterations}")
            print(f"{'='*60}")
            
            # LLM 호출 (tool 선택)
            response = self.client.chat.completions.create(
                model=self.model,
                messages=self.messages,
                tools=self.TOOLS,
                tool_choice="auto"
            )
            
            assistant_message = response.choices[0].message
            self.messages.append(assistant_message)
            
            # Tool 호출이 없으면 종료
            if not assistant_message.tool_calls:
                print("\n✅ LLM이 검증 완료 판단")
                if assistant_message.content:
                    print(f"\n💬 최종 응답:\n{assistant_message.content}")
                break
            
            # Tool 실행
            for tool_call in assistant_message.tool_calls:
                self._execute_tool(tool_call)
            
            # Max iterations 도달
            if iteration >= self.max_iterations:
                print("\n⚠️ Max iterations 도달")
                break
        
        # 최종 결과 (output_errors_sample 형식)
        output = {
            "product_name": label_data.get("product_name", "Unknown"),
            "source_html": html_file,
            "product_type": label_data.get("product_type", "Unknown"),
            "total_errors": len(self.errors),
            "errors": self.errors,
            "metadata": {
                "timestamp": datetime.now().isoformat(),
                "model": self.model,
                "iterations": iteration,
                "tool_calls": len(self.tool_calls_log)
            }
        }
        
        return output
    
    def _create_system_prompt(self) -> str:
        """System prompt 생성"""
        rag_tool_desc = """6. **rag_lookup**: Search FDA legal documents using ChromaDB vector search (⭐ NEW!)
   - Use when you need legal basis or want to verify FDA regulation details
   - Example: "What does 21 CFR 101.22 say about flavor labeling?"
""" if self.use_rag else ""
        
        return f"""You are an FDA food labeling compliance expert AI agent.
Your task is to validate food labels against FDA regulations (21 CFR 101).

You have access to these tools:
1. **dictionary_lookup**: Check if ingredient/nutrient names are FDA-approved
2. **convert_units**: Convert Korean units (ml, g) to US units (fl oz, oz)
3. **check_required_nutrients**: Verify all 15 required nutrients are present
4. **calculate_nutrition**: Validate calorie calculations and %DV
5. **check_added_sugars_format**: Verify "Includes Xg Added Sugars (Y%)" format
{rag_tool_desc}
**Validation Strategy:**
1. First, identify units and check if conversion is needed
2. Check if all required nutrients are present
3. Validate nutrition calculations
4. Check formatting (e.g., Added Sugars)
5. Verify ingredient/nutrient names against dictionary
6. {"Use RAG to get legal references for any compliance issues" if self.use_rag else ""}

**Important:**
- Be thorough and systematic
- Call tools as needed to verify compliance
- Identify ALL issues (missing items, incorrect formats, calculation errors)
- {"When uncertain about FDA regulations, use rag_lookup for authoritative answers" if self.use_rag else ""}
- Think step-by-step

After using all necessary tools, provide your final analysis."""

    def _create_user_message(self, label_data: Dict) -> str:
        """User message 생성"""
        nutrition_info = label_data.get("nutrition_info", {})
        ingredients = label_data.get("ingredients", [])
        
        return f"""Please validate this food label for FDA compliance:

**Product Information:**
- Name: {label_data.get('product_name', 'Unknown')}
- Type: {label_data.get('product_type', 'Unknown')}

**Nutrition Facts:**
- Serving Size: {nutrition_info.get('serving_size', 'N/A')}
- Servings Per Container: {nutrition_info.get('servings_per_container', 'N/A')}
- Calories: {nutrition_info.get('calories', 'N/A')}
- Nutrients: {json.dumps(nutrition_info.get('nutrients', {}), indent=2)}

**Ingredients:**
{', '.join(ingredients) if ingredients else 'N/A'}

Identify all FDA compliance issues and use the available tools to verify."""

    def _execute_tool(self, tool_call) -> None:
        """Tool 실행 및 결과 반환"""
        function_name = tool_call.function.name
        function_args = json.loads(tool_call.function.arguments)
        
        print(f"\n🔧 Tool: {function_name}")
        print(f"   Args: {json.dumps(function_args, ensure_ascii=False)}")
        
        try:
            result = self._call_tool(function_name, function_args)
            result_str = json.dumps(result, ensure_ascii=False)
            
            print(f"   ✅ Result: {result_str[:150]}...")
            
            # Log 저장
            self.tool_calls_log.append({
                "tool": function_name,
                "args": function_args,
                "result": result
            })
            
            # Tool 결과를 conversation에 추가
            self.messages.append({
                "role": "tool",
                "tool_call_id": tool_call.id,
                "name": function_name,
                "content": result_str
            })
            
            # Error 생성 (필요시)
            self._process_tool_result(function_name, function_args, result)
            
        except Exception as e:
            error_msg = f"Tool execution failed: {str(e)}"
            print(f"   ❌ Error: {error_msg}")
            
            self.messages.append({
                "role": "tool",
                "tool_call_id": tool_call.id,
                "name": function_name,
                "content": error_msg
            })
    
    def _call_tool(self, name: str, args: Dict) -> Any:
        """실제 tool 실행 (tools 모듈 사용)"""
        
        if name == "dictionary_lookup":
            # ✅ 이미 올바르게 구현됨 (tools/dictionary_loader.py 사용)
            term = args["term"]
            category = args["category"]
            
            if category == "ingredient":
                found = term in self.dictionary.get("ingredients", [])
            elif category == "allergen":
                found = term in self.dictionary.get("allergens", [])
            else:  # nutrient
                found = term in self.dictionary.get("nutrition_terms", [])
            
            return {
                "found": found,
                "term": term,
                "category": category,
                "message": f"'{term}' {'found' if found else 'NOT FOUND'} in FDA dictionary"
            }
        
        elif name == "convert_units":
            # ✅ tools/unit_conversion.py 사용 (final/steps/step6와 동일)
            try:
                # LLM args → label_data 변환
                label_data = {
                    "product_name": args.get("product_name", "Unknown"),
                    "nutrition_info": {
                        "serving_size": f"{args['value']}{args['from_unit']}",
                        "nutrients": args.get("nutrients", {})
                    }
                }
                
                result = self.unit_converter.convert(label_data)
                
                # ConversionResult → dict
                return {
                    "success": True,
                    "conversions": result.conversions,
                    "warnings": result.warnings,
                    "summary": result.summary,
                    "message": f"Converted using FDA rules (rounding, zero-display, etc.)"
                }
            except Exception as e:
                return {
                    "success": False,
                    "error": str(e),
                    "message": f"Unit conversion failed: {str(e)}"
                }
        
        elif name == "check_required_nutrients":
            # ✅ tools/required_nutrients_checker.py 사용 (final/steps/step7과 동일)
            try:
                # LLM args → label_data 변환
                label_data = {
                    "nutrition_info": {
                        "nutrients": args["nutrients"]
                    }
                }
                
                result = self.nutrient_checker.validate(label_data)
                
                return {
                    "required": result.get("required", []),
                    "found": result.get("present", []),
                    "missing": result.get("missing", []),
                    "total_required": len(result.get("required", [])),
                    "total_found": len(result.get("present", [])),
                    "is_complete": len(result.get("missing", [])) == 0,
                    "message": f"Required nutrients check: {len(result.get('missing', []))} missing"
                }
            except Exception as e:
                return {
                    "success": False,
                    "error": str(e),
                    "message": f"Nutrient check failed: {str(e)}"
                }
        
        elif name == "calculate_nutrition":
            # ✅ tools/nutrition_calculation.py 사용 (final/steps/step8과 동일)
            try:
                # LLM args → label_data 변환
                label_data = {
                    "nutrition_info": {
                        "calories": args["calories"],
                        "nutrients": {
                            "Total Fat": f"{args['total_fat_g']}g",
                            "Total Carbohydrate": f"{args['carbs_g']}g",
                            "Protein": f"{args['protein_g']}g"
                        }
                    }
                }
                
                result = self.calc_validator.validate(label_data)
                
                return {
                    "declared_calories": args["calories"],
                    "calculated_calories": result.get("calculated_calories"),
                    "errors": result.get("errors", []),
                    "warnings": result.get("warnings", []),
                    "is_valid": len(result.get("errors", [])) == 0,
                    "message": f"Calculation validation: {len(result.get('errors', []))} errors, {len(result.get('warnings', []))} warnings"
                }
            except Exception as e:
                return {
                    "success": False,
                    "error": str(e),
                    "message": f"Nutrition calculation failed: {str(e)}"
                }
        
        elif name == "check_added_sugars_format":
            # ✅ tools/added_sugars_breakdown.py 사용 (final/steps/step9와 동일)
            try:
                # LLM args → label_data 변환
                label_data = {
                    "nutrition_info": {
                        "nutrients": {
                            "Added Sugars": args["added_sugars_text"]
                        }
                    }
                }
                
                result = self.sugar_breakdown.process(label_data)
                
                return {
                    "current_format": args["added_sugars_text"],
                    "required_format": "Includes Xg Added Sugars (Y%)",
                    "errors": result.get("errors", []),
                    "warnings": result.get("warnings", []),
                    "is_valid": len(result.get("errors", [])) == 0,
                    "message": f"Sugar format check: {len(result.get('errors', []))} errors"
                }
            except Exception as e:
                return {
                    "success": False,
                    "error": str(e),
                    "message": f"Sugar format check failed: {str(e)}"
                }
        
        elif name == "rag_lookup":
            # RAG 검색
            query = args["query"]
            cfr_number = args.get("cfr_number")
            
            if not self.rag_agent:
                return {
                    "success": False,
                    "error": "RAG system not initialized",
                    "message": "RAG tool is disabled. Use --use-rag flag to enable."
                }
            
            try:
                # RAG 쿼리 실행
                rag_result = self.rag_agent.query_rag(query, n_results=3)
                
                return {
                    "success": True,
                    "query": query,
                    "cfr_number": cfr_number or "N/A",
                    "answer": rag_result.get('answer', 'No answer found'),
                    "sources": rag_result.get('sources', []),
                    "relevance": "high" if rag_result.get('sources') else "low",
                    "message": f"Found {len(rag_result.get('sources', []))} relevant documents"
                }
            except Exception as e:
                return {
                    "success": False,
                    "error": str(e),
                    "message": f"RAG lookup failed: {str(e)}"
                }
        
        else:
            raise ValueError(f"Unknown tool: {name}")
    
    def _process_tool_result(self, tool_name: str, args: Dict, result: Dict):
        """Tool 결과를 output_errors 형식으로 변환"""
        
        if tool_name == "check_required_nutrients" and result.get("missing"):
            # Missing nutrients
            for nutrient in result["missing"]:
                self.errors.append({
                    "location": {
                        "selector": "div.nutrition-facts",
                        "element_type": "nutrition-facts"
                    },
                    "missing": {
                        "item": nutrient,
                        "severity": "critical" if nutrient in ["Calories", "Total Fat", "Sodium"] else "warning",
                        "message": f"{nutrient} is required per 21 CFR 101.9"
                    },
                    "answer": {
                        "action": "add",
                        "suggestion": f"Add '{nutrient} 0mcg (0%)' to Nutrition Facts label" if "Vitamin" in nutrient else f"Add '{nutrient} 0g' to Nutrition Facts label",
                        "example": self._get_nutrient_example(nutrient)
                    },
                    "reference": {
                        "regulation": "21 CFR 101.9(c)",
                        "guidance": f"{nutrient} is a mandatory nutrient that must be declared on all FDA Nutrition Facts labels.",
                        "sources": [
                            {"source": "21 CFR 101.9 (Nutrition labeling of food)", "category": "legal"}
                        ]
                    }
                })
        
        elif tool_name == "convert_units" and result.get("success"):
            # Unit conversion needed
            self.errors.append({
                "location": {
                    "selector": "div.nutrition-facts",
                    "element_type": "serving-size"
                },
                "incorrect": {
                    "current_value": result["original"],
                    "issue": "Non-US unit detected",
                    "severity": "warning",
                    "message": "Serving size must use US customary units for FDA labels"
                },
                "answer": {
                    "action": "replace",
                    "current": result["original"],
                    "suggested": result["converted"],
                    "instruction": f"Change serving size from '{result['original']}' to '{result['converted']}'"
                },
                "reference": {
                    "regulation": "21 CFR 101.9(b)(5)",
                    "guidance": "Serving sizes must be expressed in both household measures and metric measures, with household measures listed first.",
                    "sources": [
                        {"source": "21 CFR 101.9 (Nutrition labeling of food)", "category": "legal"}
                    ]
                }
            })
        
        elif tool_name == "check_added_sugars_format" and not result.get("is_valid"):
            # Added Sugars format issue
            self.errors.append({
                "location": {
                    "selector": "div.nutrition-facts .nutrient-added-sugars",
                    "element_type": "nutrient"
                },
                "incorrect": {
                    "current_value": result["current_format"],
                    "issue": "Incorrect Added Sugars format",
                    "severity": "warning",
                    "message": "Added Sugars must follow FDA required format"
                },
                "answer": {
                    "action": "reformat",
                    "current": result["current_format"],
                    "suggested": result["required_format"],
                    "instruction": f"Change format to: '{result['required_format']}' (indented under Total Sugars)",
                    "example": "Total Sugars 27g\n  Includes 27g Added Sugars (27%)"
                },
                "reference": {
                    "regulation": "21 CFR 101.9(c)(6)(iii)",
                    "guidance": "Added sugars must be indented and formatted as 'Includes Xg Added Sugars' with %DV in parentheses.",
                    "sources": [
                        {"source": "21 CFR 101.9 (Nutrition labeling of food)", "category": "legal"}
                    ]
                }
            })
        
        elif tool_name == "dictionary_lookup" and not result.get("found"):
            # Term not found in dictionary (potential typo or non-standard term)
            category = result["category"]
            term = result["term"]
            
            self.errors.append({
                "location": {
                    "selector": f"div.{'nutrition-facts' if category == 'nutrient' else 'ingredients-section'}",
                    "element_type": category
                },
                "incorrect": {
                    "current_value": term,
                    "issue": f"{category.capitalize()} not found in FDA dictionary",
                    "severity": "info",
                    "message": f"'{term}' may be a typo or non-standard term. Verify spelling."
                },
                "answer": {
                    "action": "verify",
                    "instruction": f"Manually verify '{term}' spelling against FDA approved {category} list",
                    "note": "This term was not found in the FDA dictionary. It may be correct but uncommon, or it may be a typo."
                },
                "reference": {
                    "regulation": "21 CFR 101.4" if category == "ingredient" else "21 CFR 101.9",
                    "guidance": f"{category.capitalize()}s must use FDA-approved common or usual names.",
                    "sources": [
                        {"source": "FDA Ingredient Dictionary (extracted from official PDFs)", "category": "dictionary"}
                    ]
                }
            })
    
    def _get_nutrient_example(self, nutrient: str) -> str:
        """영양소별 예시 제공"""
        examples = {
            "Vitamin D": "Vitamin D 0mcg (0%)",
            "Calcium": "Calcium 0mg (0%)",
            "Iron": "Iron 0mg (0%)",
            "Potassium": "Potassium 0mg (0%)",
            "Saturated Fat": "Saturated Fat 0g (0%)",
            "Trans Fat": "Trans Fat 0g",
            "Cholesterol": "Cholesterol 0mg (0%)",
            "Dietary Fiber": "Dietary Fiber 0g (0%)",
            "Total Sugars": "Total Sugars 0g",
            "Added Sugars": "Includes 0g Added Sugars (0%)"
        }
        return examples.get(nutrient, f"{nutrient} 0g")
    
    def save_output(self, output: Dict, output_file: str):
        """결과를 JSON 파일로 저장"""
        output_path = Path(output_file)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(output, f, indent=2, ensure_ascii=False)
        
        print(f"\n💾 Output saved: {output_file}")


# ========== CLI 실행 ==========
if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python agents/autonomous_validator_agent.py <html_file>")
        sys.exit(1)
    
    html_file = sys.argv[1]
    
    # HTML 파싱 (기존 parser 사용)
    from parsers.html_parser import HTMLParser
    
    parser = HTMLParser()
    html_doc = parser.parse_html_file(Path(html_file))
    
    if not html_doc:
        print(f"Failed to parse HTML file: {html_file}")
        sys.exit(1)
    
    parsed_data = html_doc.to_dict()
    
    # Agent가 요구하는 형식으로 변환
    structured = parsed_data.get('structured_data', {})
    label_data = {
        "product_name": parsed_data.get('product_name'),
        "product_type": structured.get('product_type', 'Unknown'),
        "nutrition_info": structured.get('nutrition_facts', {}),
        "ingredients": structured.get('ingredients', [])
    }
    
    # Agent 실행
    agent = AutonomousValidatorAgent(max_iterations=15, use_rag=True)
    result = agent.validate_label(
        label_data=label_data,
        html_file=Path(html_file).name
    )
    
    # 결과 출력
    print("\n" + "="*60)
    print("✅ VALIDATION COMPLETE")
    print("="*60)
    print(f"Product: {result['product_name']}")
    print(f"Total Errors: {result['total_errors']}")
    print(f"Tool Calls: {result['metadata']['tool_calls']}")
    print(f"Iterations: {result['metadata']['iterations']}")
    
    # 저장
    output_file = f"test_output/autonomous_{Path(html_file).stem}.json"
    agent.save_output(result, output_file)
    
    print(f"\n📄 Full report: {output_file}")

