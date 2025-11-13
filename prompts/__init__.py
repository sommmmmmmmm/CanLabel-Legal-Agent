"""
Prompt Templates for FDA Validation

This module contains detailed prompt templates for:
- Ingredient validation (21 CFR 101.4, 101.22)
- Nutrient validation (21 CFR 101.9)
"""

from pathlib import Path

PROMPTS_DIR = Path(__file__).parent


def load_prompt(prompt_name: str) -> str:
    """
    프롬프트 템플릿 로드
    
    Args:
        prompt_name: 프롬프트 파일명 (without .txt extension)
                    - "ingredient_validation"
                    - "nutrient_validation"
    
    Returns:
        프롬프트 템플릿 문자열
    """
    prompt_file = PROMPTS_DIR / f"{prompt_name}.txt"
    
    if not prompt_file.exists():
        raise FileNotFoundError(f"Prompt template not found: {prompt_file}")
    
    with open(prompt_file, 'r', encoding='utf-8') as f:
        return f.read()


def format_ingredient_prompt(ingredient: str) -> str:
    """
    성분 검증 프롬프트 생성
    
    Args:
        ingredient: 검증할 성분명
    
    Returns:
        포맷팅된 프롬프트
    """
    template = load_prompt("ingredient_validation")
    return template.format(text=ingredient)


def format_nutrient_prompt(nutrient: str) -> str:
    """
    영양소 검증 프롬프트 생성
    
    Args:
        nutrient: 검증할 영양소명
    
    Returns:
        포맷팅된 프롬프트
    """
    template = load_prompt("nutrient_validation")
    return template.format(text=nutrient)

