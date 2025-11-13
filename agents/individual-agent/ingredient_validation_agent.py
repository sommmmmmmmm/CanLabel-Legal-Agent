#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Ingredient Validation Agent
성분 표기 검증 에이전트 (하이브리드: 룰 + RAG)

기능:
1. 🟦 룰 기반:
   - Sub-ingredients 괄호 표기 검증
   - 알레르겐 정보 존재 여부
   - FALCPA 주요 알레르겐 8종 확인
   
2. 🟩 RAG 기반:
   - 성분 순서 검증 (무게 순서대로)
   - 탄산음료 전형적 순서 확인
"""

import os
import re
from typing import Dict, List, Any, Optional
from pathlib import Path

# OpenAI
from openai import OpenAI
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

# ChromaDB
import chromadb
from chromadb.utils import embedding_functions


class IngredientValidationAgent:
    """
    성분 표기 검증 에이전트
    
    탄산음료 전형적 성분 순서:
    Water → Sweetener (HFCS/Sugar) → CO2 → Acid → Flavor
    """
    
    # FALCPA 주요 알레르겐 8종 (Food Allergen Labeling and Consumer Protection Act)
    MAJOR_ALLERGENS = [
        "milk", "eggs", "fish", "shellfish", 
        "tree nuts", "peanuts", "wheat", "soybeans"
    ]
    
    # 탄산음료 전형적 첫 번째 성분
    TYPICAL_FIRST_INGREDIENTS = [
        "water", "carbonated water", "purified water", 
        "filtered water", "sparkling water"
    ]
    
    # 탄산음료 전형적 감미료 (일반적으로 2~3번째)
    TYPICAL_SWEETENERS = [
        "high fructose corn syrup", "sugar", "cane sugar",
        "glucose", "fructose", "corn syrup"
    ]
    
    def __init__(self, chromadb_path: str = "data/chromadb"):
        """
        Args:
            chromadb_path: ChromaDB 경로
        """
        self.chromadb_path = Path(chromadb_path)
        self.collection = None
        self._initialize_chromadb()
    
    def _initialize_chromadb(self):
        """ChromaDB 초기화 (RAG용)"""
        try:
            chroma_client = chromadb.PersistentClient(path=str(self.chromadb_path))
            
            openai_ef = embedding_functions.OpenAIEmbeddingFunction(
                api_key=os.getenv("OPENAI_API_KEY"),
                model_name="text-embedding-3-small"
            )
            
            collections = chroma_client.list_collections()
            if collections:
                self.collection = chroma_client.get_collection(
                    name=collections[0].name,
                    embedding_function=openai_ef
                )
        except Exception as e:
            print(f"⚠️ ChromaDB initialization failed: {e}")
            self.collection = None
    
    def validate(self, ingredients_text: str, selector: str = "div.section") -> Dict[str, Any]:
        """
        성분 표기 검증
        
        Args:
            ingredients_text: 성분 텍스트 (예: "Water, Sugar, CO2, ...")
            selector: CSS selector
        
        Returns:
            검증 결과
        """
        errors = []
        warnings = []
        
        # 성분 파싱
        ingredients_list = self._parse_ingredients(ingredients_text)
        
        # 1. 🟦 룰 기반 검증
        
        # 1-1. Sub-ingredients 괄호 표기
        parenthesis_issues = self._validate_parenthesis(ingredients_list)
        warnings.extend(parenthesis_issues)
        
        # 1-2. 알레르겐 정보 확인
        allergen_issues = self._check_allergen_declaration(ingredients_text)
        if allergen_issues:
            warnings.extend(allergen_issues)
        
        # 2. 🟩 RAG 기반 검증 (성분 순서)
        if self.collection and len(ingredients_list) > 0:
            order_issues = self._validate_ingredient_order_with_rag(
                ingredients_list,
                ingredients_text
            )
            if order_issues:
                warnings.extend(order_issues)
        
        return {
            "success": len(errors) == 0,
            "errors": errors,
            "warnings": warnings,
            "total_issues": len(errors) + len(warnings),
            "ingredients_count": len(ingredients_list),
            "ingredients_list": ingredients_list
        }
    
    def _parse_ingredients(self, text: str) -> List[str]:
        """성분 목록 파싱"""
        # 쉼표로 분리
        parts = text.split(',')
        
        ingredients = []
        for part in parts:
            part = part.strip()
            if part:
                # 괄호 안 내용 제거 (sub-ingredients)
                main_ingredient = re.sub(r'\([^)]*\)', '', part).strip()
                if main_ingredient:
                    ingredients.append(main_ingredient)
        
        return ingredients
    
    def _validate_parenthesis(self, ingredients_list: List[str]) -> List[Dict]:
        """Sub-ingredients 괄호 표기 검증"""
        issues = []
        
        # Natural Flavor, Artificial Flavor 등은 괄호 필요
        flavor_keywords = ["flavor", "flavour", "flavoring"]
        
        for idx, ingredient in enumerate(ingredients_list):
            ingredient_lower = ingredient.lower()
            
            # Flavor 관련인데 괄호가 없는 경우
            if any(keyword in ingredient_lower for keyword in flavor_keywords):
                if '(' not in ingredient and ')' not in ingredient:
                    issues.append({
                        "location": {
                            "selector": "div.section",
                            "element_type": "ingredients-section"
                        },
                        "incorrect": {
                            "field": f"ingredients[{idx}]",
                            "current_value": ingredient,
                            "issue": "Flavor ingredients should specify type in parentheses",
                            "severity": "low",
                            "message": f"'{ingredient}' should specify flavor type (e.g., 'Natural Flavor (Lemon Lime)')"
                        },
                        "reference": {
                            "regulation": "21 CFR 101.22",
                            "guidance": "Flavors must be identified as natural or artificial with specific type when applicable"
                        }
                    })
        
        return issues
    
    def _check_allergen_declaration(self, ingredients_text: str) -> List[Dict]:
        """알레르겐 정보 확인"""
        issues = []
        text_lower = ingredients_text.lower()
        
        # 주요 알레르겐 포함 여부 확인
        found_allergens = []
        for allergen in self.MAJOR_ALLERGENS:
            if allergen in text_lower:
                found_allergens.append(allergen)
        
        # 알레르겐이 있는데 "Contains:" 문구가 없는 경우
        if found_allergens and "contains:" not in text_lower:
            issues.append({
                "location": {
                    "selector": "div.section",
                    "element_type": "ingredients-section"
                },
                "missing": {
                    "item": "Allergen statement",
                    "severity": "medium",
                    "message": f"Found potential allergens ({', '.join(found_allergens)}) but no 'Contains:' statement"
                },
                "reference": {
                    "regulation": "FALCPA (21 U.S.C. 343(w))",
                    "guidance": "Major food allergens must be declared in a 'Contains' statement or in ingredient list"
                }
            })
        
        return issues
    
    def _validate_ingredient_order_with_rag(
        self, 
        ingredients_list: List[str],
        full_text: str
    ) -> List[Dict]:
        """RAG 기반 성분 순서 검증"""
        issues = []
        
        if not self.collection:
            return issues
        
        # 1. 첫 번째 성분 확인 (물이어야 함)
        first_ingredient = ingredients_list[0].lower() if ingredients_list else ""
        
        if not any(water in first_ingredient for water in self.TYPICAL_FIRST_INGREDIENTS):
            issues.append({
                "location": {
                    "selector": "div.section",
                    "element_type": "ingredients-section"
                },
                "incorrect": {
                    "field": "ingredients[0]",
                    "current_value": ingredients_list[0],
                    "issue": "First ingredient in carbonated beverages is typically water",
                    "severity": "medium",
                    "message": f"'{ingredients_list[0]}' as first ingredient is unusual for carbonated beverages"
                },
                "reference": {
                    "regulation": "21 CFR 101.4(a)",
                    "guidance": "Ingredients must be listed in descending order of predominance by weight"
                }
            })
        
        # 2. RAG 쿼리: 성분 순서 확인
        rag_question = f"""
Are these ingredients listed in descending order by weight for a carbonated soft drink?
Ingredients: {full_text}

Typical carbonated beverage order: Water → Sweetener (Sugar/HFCS) → Carbon Dioxide → Acid → Flavor

Is this order correct?
"""
        
        try:
            rag_response = self._query_rag(rag_question)
            
            # RAG 응답을 바탕으로 순서 이슈 추가
            issues.append({
                "location": {
                    "selector": "div.section",
                    "element_type": "ingredients-section"
                },
                "incorrect": {
                    "current_value": full_text,
                    "issue": "Ingredient order should be descending by weight",
                    "severity": "info",
                    "message": f"Verify ingredient order ({len(ingredients_list)} ingredients)"
                },
                "reference": {
                    "regulation": "21 CFR 101.4(a)",
                    "guidance": rag_response["answer"][:200] + "...",
                    "sources": rag_response.get("sources", [])[:2]
                }
            })
            
        except Exception as e:
            print(f"⚠️ RAG query failed: {e}")
        
        return issues
    
    def _query_rag(self, question: str) -> Dict[str, Any]:
        """RAG 쿼리 (기존 RAG Agent와 동일한 방식)"""
        try:
            results = self.collection.query(
                query_texts=[question],
                n_results=3
            )
            
            if not results['documents'][0]:
                return {
                    "answer": "No relevant documents found.",
                    "sources": []
                }
            
            # 컨텍스트 구성
            context_parts = []
            sources = []
            
            for i, (doc, metadata) in enumerate(zip(results['documents'][0], results['metadatas'][0])):
                source = metadata.get('source', 'Unknown')
                context_parts.append(f"[Document {i+1} from {source}]")
                context_parts.append(doc)
                context_parts.append("")
                
                sources.append({
                    "source": source,
                    "category": metadata.get('category', 'unknown')
                })
            
            context = "\n".join(context_parts)
            
            # LLM 답변 생성
            response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {
                        "role": "system",
                        "content": "You are an FDA food labeling regulations expert. Answer questions based on FDA documents."
                    },
                    {
                        "role": "user",
                        "content": f"""FDA Documents Context:
{context}

Question: {question}

Provide a detailed answer with specific FDA regulation references."""
                    }
                ],
                temperature=0.3,
                max_tokens=500
            )
            
            answer = response.choices[0].message.content
            
            return {
                "answer": answer,
                "sources": sources
            }
            
        except Exception as e:
            return {
                "answer": f"Query failed: {str(e)}",
                "sources": []
            }


# ========== 테스트 코드 ==========

if __name__ == "__main__":
    agent = IngredientValidationAgent(chromadb_path="data/chromadb")
    
    # 테스트 성분 텍스트
    test_ingredients = "Purified Water, High Fructose Corn Syrup, Sugar, Carbon Dioxide, Citric Acid, Natural Flavor (Lemon Lime Flavor)."
    
    result = agent.validate(test_ingredients)
    
    print("=" * 70)
    print("🧪 Ingredient Validation Test")
    print("=" * 70)
    print(f"Success: {result['success']}")
    print(f"Ingredients count: {result['ingredients_count']}")
    print(f"Total issues: {result['total_issues']}")
    print(f"  Errors: {len(result['errors'])}")
    print(f"  Warnings: {len(result['warnings'])}")
    
    if result['warnings']:
        print("\n⚠️ Warnings:")
        for warning in result['warnings']:
            if 'incorrect' in warning:
                print(f"  - {warning['incorrect']['message']}")
            elif 'missing' in warning:
                print(f"  - {warning['missing']['message']}")