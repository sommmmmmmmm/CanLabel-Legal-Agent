"""
Autonomous Validator Agent 테스트
Tool Annotation 기반 자율 검증 에이전트 테스트
"""

import sys
import json
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from parsers.html_parser import HTMLParser
from agents.autonomous_validator_agent import AutonomousValidatorAgent


def test_autonomous_validation():
    """Autonomous agent로 label 검증"""
    
    print("="*70)
    print("🤖 AUTONOMOUS VALIDATOR AGENT TEST")
    print("="*70)
    print()
    
    # HTML 파일 경로
    html_file = "html_input/chilsung_cidar.html"
    
    if not Path(html_file).exists():
        print(f"❌ HTML file not found: {html_file}")
        return
    
    print(f"📄 Input: {html_file}\n")
    
    # STEP 1: HTML 파싱
    print("STEP 1: HTML Parsing...")
    parser = HTMLParser()
    html_doc = parser.parse_html_file(Path(html_file))
    
    if not html_doc:
        print(f"❌ Failed to parse HTML file")
        return None
    
    parsed_data = html_doc.to_dict()
    print(f"✅ Parsed: {parsed_data.get('product_name')}")
    
    # structured_data 안에 정보가 있음
    structured = parsed_data.get('structured_data', {})
    ingredients = structured.get('ingredients', [])
    nutrition_facts = structured.get('nutrition_facts', {})
    nutrients = nutrition_facts.get('nutrients', {})
    
    print(f"   - Ingredients: {len(ingredients)}")
    print(f"   - Nutrients: {len(nutrients)}")
    
    # Agent가 요구하는 형식으로 변환
    label_data = {
        "product_name": parsed_data.get('product_name'),
        "product_type": structured.get('product_type', 'Unknown'),
        "nutrition_info": nutrition_facts,
        "ingredients": ingredients
    }
    
    # STEP 2: Autonomous Validation
    print("\nSTEP 2: Autonomous Validation (Tool Annotation + RAG)...")
    agent = AutonomousValidatorAgent(
        model="gpt-4o-mini",
        max_iterations=15,
        use_rag=True  # ⭐ RAG 활성화!
    )
    
    result = agent.validate_label(
        label_data=label_data,
        html_file=Path(html_file).name
    )
    
    # STEP 3: 결과 출력
    print("\n" + "="*70)
    print("✅ VALIDATION COMPLETE")
    print("="*70)
    print(f"\n📊 Summary:")
    print(f"   Product: {result['product_name']}")
    print(f"   Total Errors: {result['total_errors']}")
    print(f"   Iterations: {result['metadata']['iterations']}")
    print(f"   Tool Calls: {result['metadata']['tool_calls']}")
    
    # 오류 상세 출력
    if result['errors']:
        print(f"\n❌ Errors Found ({result['total_errors']}):")
        for i, error in enumerate(result['errors'], 1):
            print(f"\n{i}. Location: {error['location']['element_type']}")
            
            if 'missing' in error:
                print(f"   Missing: {error['missing']['item']}")
                print(f"   Severity: {error['missing']['severity']}")
            elif 'incorrect' in error:
                print(f"   Issue: {error['incorrect']['issue']}")
                print(f"   Current: {error['incorrect'].get('current_value', 'N/A')[:50]}...")
            
            # Answer 출력
            if 'answer' in error:
                answer = error['answer']
                print(f"   ✅ Answer: {answer.get('action', 'N/A').upper()}")
                if 'suggestion' in answer:
                    print(f"      → {answer['suggestion']}")
                if 'instruction' in answer:
                    print(f"      → {answer['instruction']}")
            
            # Reference 출력
            if 'reference' in error:
                print(f"   📜 Regulation: {error['reference'].get('regulation', 'N/A')}")
    else:
        print("\n✅ No errors found! Label is FDA compliant.")
    
    # STEP 4: 결과 저장
    output_file = f"test_output/autonomous_{Path(html_file).stem}.json"
    agent.save_output(result, output_file)
    
    print(f"\n📄 Full report saved: {output_file}")
    
    # Tool 호출 로그
    print(f"\n🔧 Tool Calls Log ({len(agent.tool_calls_log)}):")
    for i, call in enumerate(agent.tool_calls_log, 1):
        print(f"{i}. {call['tool']}")
        print(f"   Args: {json.dumps(call['args'], ensure_ascii=False)}")
        result_preview = str(call['result'])[:100]
        print(f"   Result: {result_preview}...")
    
    return result


if __name__ == "__main__":
    result = test_autonomous_validation()

