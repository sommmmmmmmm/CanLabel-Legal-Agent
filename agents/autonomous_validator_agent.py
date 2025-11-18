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
from tools.style_validator import StyleValidator

# Error adapters
from agents.error_adapters import AdapterFactory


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
                "name": "check_label_formatting",
                "description": """Verify nutrition label formatting (font sizes, indentation, dividers) per 21 CFR 101.9(d).
Checks: Nutrition Facts title font (≥13pt), Calories font (≥8pt), nutrient font (≥8pt), Added Sugars indentation, divider thickness (≥6pt).""",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "check_all": {
                            "type": "boolean",
                            "description": "Check all formatting aspects"
                        }
                    },
                    "required": []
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
        self.style_validator = StyleValidator()
        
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
        html_file: str = "unknown.html",
        html_content: str = None
    ) -> Dict[str, Any]:
        """
        Label 검증 (자율적으로 tool 선택)
        
        Args:
            label_data: 파싱된 label 데이터
            html_file: 원본 HTML 파일명
            html_content: 원본 HTML 내용 (CSS 검증용)
        
        Returns:
            output_errors_sample 형식 (answer 포함)
        """
        print("🤖 Autonomous Validation Agent 시작...\n")
        
        # Store label_data and html_content for tools to access
        self.current_label_data = label_data
        self.current_html_content = html_content
        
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
        final_response = None  # 최종 응답 저장
        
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
                    final_response = assistant_message.content  # 저장
                    print(f"\n💬 최종 응답:\n{final_response}")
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
                "tool_calls": len(self.tool_calls_log),
                "final_response_available": final_response is not None
            }
        }
        
        # final_response를 별도로 저장 (JSON에는 포함하지 않음)
        self.final_response = final_response
        
        return output
    
    def _create_system_prompt(self) -> str:
        """System prompt 생성"""
        rag_tool_desc = """6. **rag_lookup**: Search FDA legal documents using ChromaDB vector search (⭐ PRIORITY!)
   - 891 documents from 21 CFR, FDA Guidance, and nutrition labeling resources
   - Use this to find legal basis for EVERY compliance issue
   - Example: "What are the requirements for nutrition labeling?" or "What nutrients must be on labels?"
""" if self.use_rag else ""
        
        rag_strategy = """6. **Use rag_lookup to find legal references** - IMPORTANT: For each issue you find, look up the relevant CFR regulation!
""" if self.use_rag else ""
        
        rag_reminder = """- **IMPORTANT**: Use rag_lookup extensively to cite specific CFR sections for each compliance issue
- Dictionary lookup often returns "NOT FOUND" - use RAG to verify if ingredients are actually allowed
""" if self.use_rag else ""
        
        return f"""You are an FDA food labeling compliance expert AI agent.
Your task is to validate food labels against FDA regulations (21 CFR 101).

You have access to these tools:
1. **dictionary_lookup**: Check if ingredient/nutrient names are FDA-approved  
2. **convert_units**: Convert Korean units (ml, g) to US units (fl oz, oz)
3. **check_required_nutrients**: Verify all 15 required nutrients are present
4. **calculate_nutrition**: Validate calorie calculations and %DV
5. **check_added_sugars_format**: Verify "Includes Xg Added Sugars (Y%)" format
6. **check_label_formatting**: Verify font sizes, indentation, dividers per 21 CFR 101.9(d)
{rag_tool_desc}
**Validation Strategy:**
1. First, identify units and check if conversion is needed
2. Check if all required nutrients are present using check_required_nutrients
3. Validate nutrition calculations
4. Check formatting (e.g., Added Sugars)
5. Verify ingredient/nutrient names against dictionary
6. Check label formatting (fonts, indentation, dividers) using check_label_formatting
{rag_strategy}
**Important:**
- Be thorough and systematic
- Call tools as needed to verify compliance
- Identify ALL issues (missing items, incorrect formats, calculation errors)
{rag_reminder}- Think step-by-step

**Special Instruction for Dictionary Lookup:**
- If dictionary_lookup returns found=false for an ingredient/nutrient:
  1. DO NOT immediately report it as an error
  2. Use rag_lookup to verify if it's FDA-approved (e.g., "Is [term] allowed as an ingredient per FDA?")
  3. ONLY report as error if RAG confirms it's truly non-compliant or misspelled
  4. If RAG confirms it's FDA-approved (GRAS, common name, etc.), DO NOT report as error

After using all necessary tools, provide your final analysis with legal citations."""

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
            # ✅ tools/unit_conversion.py 사용 (실제 label_data 활용)
            try:
                # 실제 label_data 사용 (동적 계산을 위해 volume 정보 필요)
                if hasattr(self, 'current_label_data'):
                    label_data = self.current_label_data
                else:
                    # Fallback: LLM args → label_data 변환
                    label_data = {
                        "product_name": args.get("product_name", "Unknown"),
                        "nutrition_info": {
                            "serving_size": f"{args['value']}{args['from_unit']}",
                            "nutrients": args.get("nutrients", {})
                        }
                    }
                
                result = self.unit_converter.convert(label_data)
                
                # ConversionResult → dict
                result_dict = result.to_dict()
                return {
                    "success": True,
                    "conversions": result_dict.get("conversions", []),
                    "warnings": result_dict.get("warnings", []),
                    "summary": result_dict.get("summary", {}),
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
                # Use actual label_data from HTML, not LLM's list
                # This ensures we check what's ACTUALLY in the label
                if hasattr(self, 'current_label_data'):
                    label_data = self.current_label_data
                else:
                    # Fallback: use LLM's list (less accurate)
                    nutrients_list = args["nutrients"]
                    nutrients_dict = {name: "present" for name in nutrients_list}
                    label_data = {
                        "nutrition_info": {
                            "nutrients": nutrients_dict,
                            "calories": "present"
                        }
                    }
                
                result = self.nutrient_checker.validate(label_data)
                
                # RequiredNutrientsChecker returns "missing_required", not "missing"
                missing = result.get("missing_required", result.get("missing", []))
                
                # Calculate which nutrients are present
                nutrition_info = label_data.get("nutrition_info", {})
                nutrients = nutrition_info.get("nutrients", {})
                present = list(nutrients.keys())
                
                return {
                    "success": True,
                    "required": result.get("required", []),
                    "found": present,
                    "missing": missing,
                    "total_required": len(result.get("required", [])),
                    "total_found": len(present),
                    "is_complete": len(missing) == 0,
                    "message": f"Found {len(present)} nutrients. Missing {len(missing)} required nutrients: {', '.join(missing) if missing else 'None'}"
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
                # Use actual label_data instead of LLM's limited input
                if hasattr(self, 'current_label_data'):
                    label_data = self.current_label_data
                else:
                    # Fallback: construct minimal label_data from LLM args
                    label_data = {
                        "nutrition_info": {
                            "nutrients": {
                                "Added Sugars": args["added_sugars_text"]
                            }
                        }
                    }
                
                result = self.sugar_breakdown.process(label_data)
                formatted_display = result.get("formatted_display", {})
                
                # Extract correct format with proper %DV
                suggested_format = "Includes Xg Added Sugars Y%"
                if formatted_display and "Added Sugars" in formatted_display:
                    added_sugars_info = formatted_display["Added Sugars"]
                    if isinstance(added_sugars_info, dict):
                        suggested_format = added_sugars_info.get("display", suggested_format)
                
                return {
                    "success": result.get("success", True),
                    "current_format": args["added_sugars_text"],
                    "required_format": suggested_format,
                    "formatted_display": formatted_display,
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
        
        elif name == "check_label_formatting":
            # CSS 스타일 검증
            try:
                # Use stored HTML content
                if hasattr(self, 'current_html_content'):
                    html_content = self.current_html_content
                else:
                    return {
                        "success": False,
                        "error": "HTML content not available",
                        "message": "Cannot validate formatting without HTML content"
                    }
                
                result = self.style_validator.validate(html_content)
                
                return {
                    "success": result["success"],
                    "errors": result["errors"],
                    "warnings": result["warnings"],
                    "total_issues": result["total_issues"],
                    "message": f"Style validation: {len(result['errors'])} errors, {len(result['warnings'])} warnings"
                }
            except Exception as e:
                return {
                    "success": False,
                    "error": str(e),
                    "message": f"Style validation failed: {str(e)}"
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
        """
        Tool 결과를 output_errors 형식으로 변환
        
        Adapter 패턴 사용:
        - Tool: 검증 로직만 담당 (재사용 가능)
        - Adapter: 출력 형식 변환 담당 (유연한 형식 변경)
        """
        # Adapter 선택
        adapter = AdapterFactory.get_adapter(tool_name)
        
        if adapter:
            # Adapter를 통해 변환
            errors = adapter.convert(result, args)
            self.errors.extend(errors)
        # dictionary_lookup, rag_lookup, calculate_nutrition은 에러 생성 안 함
    
    # ========== 하위 호환성을 위한 Helper Methods (곧 제거 예정) ==========
    
    def _process_tool_result_OLD(self, tool_name: str, args: Dict, result: Dict):
        """
        [DEPRECATED] 기존 방식 (참고용)
        새 코드는 위의 _process_tool_result 사용
        """
        if tool_name == "check_required_nutrients" and result.get("missing"):
            # Missing nutrients
            for nutrient in result["missing"]:
                # Determine severity and position
                severity = "critical" if nutrient in ["Calories", "Total Fat", "Sodium", "Saturated Fat", "Trans Fat"] else "warning"
                
                # Special handling for indented nutrients
                if nutrient == "Saturated Fat":
                    position_info = "Under Total Fat, indented"
                    instruction = "Insert this line under 'Total Fat' and indent it"
                elif nutrient == "Trans Fat":
                    position_info = "Under Saturated Fat, indented"
                    instruction = "Insert this line under 'Saturated Fat' and indent it"
                    note = "Trans Fat does not require %DV"
                elif nutrient == "Dietary Fiber":
                    position_info = "Under Total Carbohydrate, indented"
                    instruction = "Insert this line under 'Total Carbohydrate' and indent it"
                elif nutrient in ["Vitamin D", "Calcium", "Iron", "Potassium"]:
                    position_info = "After Protein, at the bottom section"
                    instruction = f"Add this line at the bottom of the nutrient list, after Protein"
                else:
                    position_info = "In appropriate section"
                    instruction = f"Add '{self._get_nutrient_example(nutrient)}' to Nutrition Facts"
                
                # Build error entry
                error_entry = {
                    "location": {
                        "selector": "div.nutrition-facts",
                        "element_type": "nutrition-facts"
                    },
                    "missing": {
                        "item": nutrient,
                        "severity": severity,
                        "message": f"{nutrient} is required per 21 CFR 101.9"
                    },
                    "answer": {
                        "action": "add",
                        "suggestion": f"Add '{self._get_nutrient_example(nutrient)}' to Nutrition Facts label",
                        "example": self._get_nutrient_example(nutrient),
                        "instruction": instruction,
                        "position": position_info
                    },
                    "reference": {
                        "regulation": self._get_nutrient_cfr(nutrient),
                        "guidance": self._get_nutrient_guidance(nutrient),
                        "sources": [
                            {"source": "21 CFR 101.9 (Nutrition labeling of food)", "category": "legal"}
                        ]
                    }
                }
                
                # Add note for Trans Fat
                if nutrient == "Trans Fat":
                    error_entry["answer"]["note"] = "Trans Fat does not require %DV"
                
                self.errors.append(error_entry)
        
        elif tool_name == "convert_units" and result.get("success"):
            # Unit conversion needed - only for serving size
            conversions = result.get("conversions", [])
            for conversion in conversions:
                field = conversion.get("field", "")
                original = conversion.get("original", "N/A")
                converted = conversion.get("converted", "N/A")
                
                # Only create error for actual serving size conversions
                # Skip nutrients (mg, g are already FDA-approved units for nutrients)
                if "serving" in field.lower():
                    self.errors.append({
                        "location": {
                            "selector": "div.nutrition-facts",
                            "element_type": "serving-size"
                        },
                        "incorrect": {
                            "current_value": original,
                            "issue": "Serving size format needs adjustment",
                            "severity": "critical",
                            "message": "Serving size should include both US and metric units"
                        },
                        "answer": {
                            "action": "replace",
                            "current": original,
                            "suggested": converted,
                            "instruction": f"Change serving size from '{original}' to '{converted}'"
                        },
                        "reference": {
                            "regulation": "21 CFR 101.9(b)(5)",
                            "guidance": "Serving sizes must be expressed in both household measures and metric measures, with household measures listed first.",
                            "sources": [
                                {"source": "21 CFR 101.9 (Nutrition labeling of food)", "category": "legal"}
                            ]
                        }
                    })
                    break  # Only report serving size once
        
        elif tool_name == "check_added_sugars_format" and not result.get("is_valid"):
            # Added Sugars format issue
            suggested_format = result.get("required_format", "Includes Xg Added Sugars Y%")
            
            # Extract Total Sugars and Added Sugars amounts for example
            formatted_display = result.get("formatted_display", {})
            total_sugars_amount = "Xg"
            added_sugars_display = suggested_format
            
            if formatted_display:
                if "Total Sugars" in formatted_display:
                    total_sugars_amount = formatted_display["Total Sugars"]
                if "Added Sugars" in formatted_display and isinstance(formatted_display["Added Sugars"], dict):
                    added_sugars_display = formatted_display["Added Sugars"].get("display", suggested_format)
            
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
                    "suggested": suggested_format,
                    "instruction": f"Change format to: '{suggested_format}' (indented under Total Sugars)",
                    "example": f"Total Sugars {total_sugars_amount}\n  {added_sugars_display}"
                },
                "reference": {
                    "regulation": "21 CFR 101.9(c)(6)(iii)",
                    "guidance": "Added sugars must be indented and formatted as 'Includes Xg Added Sugars' with %DV in parentheses.",
                    "sources": [
                        {"source": "21 CFR 101.9 (Nutrition labeling of food)", "category": "legal"}
                    ]
                }
            })
        
        elif tool_name == "check_label_formatting":
            # CSS 스타일 검증 결과 처리
            if result.get("errors"):
                for error in result["errors"]:
                    self.errors.append({
                        "location": {
                            "selector": "div.nutrition-facts",
                            "element_type": "formatting"
                        },
                        "incorrect": {
                            "current_value": error.get("current", "N/A"),
                            "issue": error.get("message", "Formatting issue"),
                            "severity": error.get("severity", "warning"),
                            "message": error.get("message", "")
                        },
                        "answer": {
                            "action": "adjust",
                            "current": error.get("current", "N/A"),
                            "suggested": error.get("required", "N/A"),
                            "instruction": f"Adjust {error.get('field', 'formatting')} to meet FDA requirements"
                        },
                        "reference": {
                            "regulation": error.get("regulation", "21 CFR 101.9(d)"),
                            "guidance": f"Label formatting must meet FDA requirements for {error.get('field', 'visibility')}",
                            "sources": [
                                {"source": "21 CFR 101.9 (Nutrition labeling of food)", "category": "legal"}
                            ]
                        }
                    })
            
            if result.get("warnings"):
                for warning in result["warnings"]:
                    self.errors.append({
                        "location": {
                            "selector": "div.nutrition-facts",
                            "element_type": "formatting"
                        },
                        "incorrect": {
                            "current_value": warning.get("current", "N/A"),
                            "issue": warning.get("message", "Formatting warning"),
                            "severity": warning.get("severity", "info"),
                            "message": warning.get("message", "")
                        },
                        "answer": {
                            "action": "adjust",
                            "current": warning.get("current", "N/A"),
                            "suggested": warning.get("required", "N/A"),
                            "instruction": f"Consider adjusting {warning.get('field', 'formatting')} for better compliance"
                        },
                        "reference": {
                            "regulation": warning.get("regulation", "21 CFR 101.9(d)"),
                            "guidance": f"Recommended formatting for {warning.get('field', 'readability')}",
                            "sources": [
                                {"source": "21 CFR 101.9 (Nutrition labeling of food)", "category": "legal"}
                            ]
                        }
                    })
        
        elif tool_name == "dictionary_lookup" and not result.get("found"):
            # Term not found in dictionary
            # DO NOT automatically add as error - let LLM verify via RAG first
            # LLM will use rag_lookup to confirm if the term is FDA-approved
            # Only report as error if RAG confirms it's truly non-compliant
            pass  # LLM handles this via RAG verification
    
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
    
    def _get_nutrient_cfr(self, nutrient: str) -> str:
        """영양소별 CFR 참조"""
        cfr_refs = {
            "Saturated Fat": "21 CFR 101.9(c)(2)(i)",
            "Trans Fat": "21 CFR 101.9(c)(2)(ii)",
            "Cholesterol": "21 CFR 101.9(c)(3)",
            "Dietary Fiber": "21 CFR 101.9(c)(6)(i)",
            "Total Sugars": "21 CFR 101.9(c)(6)(ii)",
            "Added Sugars": "21 CFR 101.9(c)(6)(iii)",
            "Vitamin D": "21 CFR 101.9(c)(8)(ii)(A)",
            "Calcium": "21 CFR 101.9(c)(8)(ii)(B)",
            "Iron": "21 CFR 101.9(c)(8)(ii)(C)",
            "Potassium": "21 CFR 101.9(c)(8)(ii)(D)"
        }
        return cfr_refs.get(nutrient, "21 CFR 101.9(c)")
    
    def _get_nutrient_guidance(self, nutrient: str) -> str:
        """영양소별 가이던스"""
        guidance = {
            "Saturated Fat": "Saturated Fat is a mandatory nutrient that must be declared on all FDA Nutrition Facts labels. It must be indented under Total Fat.",
            "Trans Fat": "Trans Fat must be declared immediately after Saturated Fat. No %DV is required for Trans Fat.",
            "Vitamin D": "Vitamin D is one of the four mandatory micronutrients (Vitamin D, Calcium, Iron, Potassium) that must be declared on FDA labels.",
            "Calcium": "Calcium is one of the four mandatory micronutrients that must be declared on FDA labels.",
            "Iron": "Iron is one of the four mandatory micronutrients that must be declared on FDA labels.",
            "Potassium": "Potassium is one of the four mandatory micronutrients that must be declared on FDA labels.",
            "Dietary Fiber": "Dietary Fiber must be declared and indented under Total Carbohydrate.",
            "Total Sugars": "Total Sugars must be declared and indented under Total Carbohydrate.",
            "Added Sugars": "Added Sugars must be declared as 'Includes Xg Added Sugars' indented under Total Sugars."
        }
        return guidance.get(nutrient, f"{nutrient} is a mandatory nutrient that must be declared on all FDA Nutrition Facts labels.")
    
    def save_output(self, output: Dict, output_file: str):
        """결과를 JSON 파일로 저장"""
        output_path = Path(output_file)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        # JSON 저장 (구조화된 에러 데이터)
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(output, f, indent=2, ensure_ascii=False)
        
        print(f"\n💾 Output saved: {output_file}")
        
        # Report 저장 (최종 응답 + 요약) - 주석 처리
        # if hasattr(self, 'final_response') and self.final_response:
        #     report_file = output_path.with_suffix('.report.md')
        #     self.save_report(output, report_file)
        #     print(f"📝 Report saved: {report_file}")
    
    def save_report(self, output: Dict, report_file: Path):
        """사람이 읽기 쉬운 리포트 생성 (Markdown)"""
        report = []
        
        # 헤더
        report.append("# FDA Label Validation Report")
        report.append("")
        report.append(f"**Product**: {output['product_name']}")
        report.append(f"**Source**: {output['source_html']}")
        report.append(f"**Date**: {output['metadata']['timestamp']}")
        report.append(f"**Model**: {output['metadata']['model']}")
        report.append("")
        report.append("---")
        report.append("")
        
        # 요약
        report.append("## 📊 Summary")
        report.append("")
        report.append(f"- **Total Errors Found**: {output['total_errors']}")
        report.append(f"- **Iterations**: {output['metadata']['iterations']}")
        report.append(f"- **Tool Calls**: {output['metadata']['tool_calls']}")
        report.append("")
        
        # 에러 통계
        if output['errors']:
            error_types = {}
            for error in output['errors']:
                if 'missing' in error:
                    error_types['missing'] = error_types.get('missing', 0) + 1
                elif 'incorrect' in error:
                    error_types['incorrect'] = error_types.get('incorrect', 0) + 1
            
            report.append("### Error Breakdown")
            report.append("")
            for error_type, count in error_types.items():
                report.append(f"- **{error_type.title()}**: {count}")
            report.append("")
        
        report.append("---")
        report.append("")
        
        # 최종 응답 (LLM 분석)
        report.append("## 💬 AI Analysis")
        report.append("")
        if self.final_response:
            report.append(self.final_response)
        else:
            report.append("*No final response available (max iterations reached)*")
        report.append("")
        report.append("---")
        report.append("")
        
        # 상세 에러 목록
        report.append("## 🔍 Detailed Findings")
        report.append("")
        
        if not output['errors']:
            report.append("✅ **No compliance issues found!**")
            report.append("")
        else:
            for i, error in enumerate(output['errors'], 1):
                report.append(f"### {i}. ")
                
                # 에러 제목
                if 'missing' in error:
                    item = error['missing']['item']
                    severity = error['missing'].get('severity', 'unknown')
                    report.append(f"Missing: {item} ({severity})")
                elif 'incorrect' in error:
                    issue = error['incorrect'].get('issue', 'Issue')
                    severity = error['incorrect'].get('severity', 'unknown')
                    report.append(f"{issue} ({severity})")
                else:
                    report.append("Unknown Issue")
                
                report.append("")
                
                # Location
                if 'location' in error:
                    loc = error['location']
                    report.append(f"**Location**: `{loc.get('selector', 'N/A')}` ({loc.get('element_type', 'N/A')})")
                    report.append("")
                
                # Answer/Suggestion
                if 'answer' in error:
                    ans = error['answer']
                    report.append(f"**Action**: {ans.get('action', 'N/A')}")
                    if 'suggestion' in ans:
                        report.append(f"**Suggestion**: {ans['suggestion']}")
                    if 'example' in ans:
                        report.append(f"**Example**: `{ans['example']}`")
                    report.append("")
                
                # Reference
                if 'reference' in error:
                    ref = error['reference']
                    report.append(f"**Regulation**: {ref.get('regulation', 'N/A')}")
                    if 'guidance' in ref:
                        report.append(f"**Guidance**: {ref['guidance']}")
                    report.append("")
                
                report.append("---")
                report.append("")
        
        # 푸터
        report.append("## 📚 Resources")
        report.append("")
        report.append("- [FDA Food Labeling Guide](https://www.fda.gov/food/guidance-regulation-food-and-dietary-supplements/food-labeling-nutrition)")
        report.append("- [21 CFR Part 101](https://www.ecfr.gov/current/title-21/chapter-I/subchapter-B/part-101)")
        report.append("")
        report.append("---")
        report.append("")
        report.append("*Generated by CanLabel FDA Validator (Autonomous Agent)*")
        
        # 파일 저장
        with open(report_file, 'w', encoding='utf-8') as f:
            f.write('\n'.join(report))
        
        # 빈 문자열 처리
        report = [line for line in report if line != "" or report[report.index(line)-1:report.index(line)] != [""]]


# ========== CLI 실행 ==========
if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python agents/autonomous_validator_agent.py <html_file>")
        sys.exit(1)
    
    html_file = sys.argv[1]
    
    # Read raw HTML content for CSS validation
    with open(html_file, 'r', encoding='utf-8') as f:
        html_content = f.read()
    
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
        html_file=Path(html_file).name,
        html_content=html_content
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

