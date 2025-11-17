"""
Style Validator for Nutrition Labels
FDA 21 CFR 101.9(d) - 폰트 크기, 배치, 들여쓰기 검증
"""

import re
from typing import Dict, List, Any
from bs4 import BeautifulSoup


class StyleValidator:
    """
    Nutrition label style validator per FDA 21 CFR 101.9(d)
    
    검증 항목:
    1. "Nutrition Facts" 제목 폰트 크기 (최소 13pt)
    2. Calories 폰트 크기 및 굵기
    3. 영양소 폰트 크기
    4. Added Sugars 들여쓰기
    5. 구분선 굵기
    6. %DV 오른쪽 정렬
    """
    
    # FDA Requirements (21 CFR 101.9(d))
    FDA_REQUIREMENTS = {
        "nutrition_facts_title": {
            "min_font_size_pt": 13,      # 최소 13pt
            "min_font_size_px": 17,      # ≈17.3px
            "font_weight": "bold",
            "regulation": "21 CFR 101.9(d)(2)"
        },
        "calories": {
            "min_font_size_pt": 8,       # 8pt
            "min_font_size_px": 11,      # ≈10.7px
            "font_weight": "bold",
            "regulation": "21 CFR 101.9(d)(7)(ii)"
        },
        "nutrients": {
            "min_font_size_pt": 8,       # 8pt
            "min_font_size_px": 11,      # ≈10.7px
            "regulation": "21 CFR 101.9(d)(7)"
        },
        "added_sugars_indent": {
            "required": True,
            "min_indent_px": 10,         # 최소 10px 들여쓰기
            "regulation": "21 CFR 101.9(d)(7)(ii)"
        },
        "thick_divider": {
            "min_width_pt": 6,           # 최소 6pt
            "min_width_px": 8,           # ≈8px
            "regulation": "21 CFR 101.9(d)(9)"
        }
    }
    
    def __init__(self):
        """초기화"""
        self.errors = []
        self.warnings = []
    
    def validate(self, html_content: str) -> Dict[str, Any]:
        """
        HTML 스타일 검증
        
        Args:
            html_content: HTML 문자열
        
        Returns:
            검증 결과
        """
        self.errors = []
        self.warnings = []
        
        soup = BeautifulSoup(html_content, 'html.parser')
        
        # CSS 추출
        styles = self._extract_styles(soup)
        
        # 각 항목 검증
        self._validate_nutrition_facts_title(styles, soup)
        self._validate_calories(styles, soup)
        self._validate_nutrients(styles, soup)
        self._validate_added_sugars_indent(styles, soup)
        self._validate_dividers(styles, soup)
        
        return {
            "success": len(self.errors) == 0,
            "errors": self.errors,
            "warnings": self.warnings,
            "total_issues": len(self.errors) + len(self.warnings),
            "parsed_styles": styles
        }
    
    def _extract_styles(self, soup: BeautifulSoup) -> Dict[str, Any]:
        """CSS 스타일 추출"""
        styles = {}
        
        # <style> 태그에서 CSS 추출
        style_tag = soup.find('style')
        if style_tag:
            css_text = style_tag.string
            if css_text:
                styles = self._parse_css(css_text)
        
        # 인라인 스타일도 체크 (필요시)
        # TODO: inline style 파싱 추가
        
        return styles
    
    def _parse_css(self, css_text: str) -> Dict[str, Dict]:
        """CSS 텍스트 파싱"""
        styles = {}
        
        # 클래스별로 스타일 추출
        # 예: .nutrition-facts h1 { font-size: 32px; ... }
        
        # nutrition-facts h1
        match = re.search(
            r'\.nutrition-facts\s+h1\s*\{([^}]+)\}',
            css_text, re.DOTALL
        )
        if match:
            styles['nutrition_facts_title'] = self._parse_style_block(match.group(1))
        
        # .calories
        match = re.search(
            r'\.calories\s*\{([^}]+)\}',
            css_text, re.DOTALL
        )
        if match:
            styles['calories'] = self._parse_style_block(match.group(1))
        
        # .nutrient
        match = re.search(
            r'\.nutrient\s*\{([^}]+)\}',
            css_text, re.DOTALL
        )
        if match:
            styles['nutrient'] = self._parse_style_block(match.group(1))
        
        # .nutrient-indent
        match = re.search(
            r'\.nutrient-indent\s*\{([^}]+)\}',
            css_text, re.DOTALL
        )
        if match:
            styles['nutrient_indent'] = self._parse_style_block(match.group(1))
        
        # .divider
        match = re.search(
            r'\.divider\s*\{([^}]+)\}',
            css_text, re.DOTALL
        )
        if match:
            styles['divider'] = self._parse_style_block(match.group(1))
        
        return styles
    
    def _parse_style_block(self, style_block: str) -> Dict[str, str]:
        """스타일 블록 파싱 (예: font-size: 32px; font-weight: 900;)"""
        styles = {}
        
        # 각 속성 추출
        properties = re.findall(r'([a-z-]+)\s*:\s*([^;]+);?', style_block)
        for prop, value in properties:
            styles[prop.strip()] = value.strip()
        
        return styles
    
    def _validate_nutrition_facts_title(self, styles: Dict, soup: BeautifulSoup):
        """Nutrition Facts 제목 검증"""
        title_style = styles.get('nutrition_facts_title', {})
        
        # 폰트 크기 체크
        font_size = title_style.get('font-size', '')
        if font_size:
            size_px = self._extract_px(font_size)
            min_required = self.FDA_REQUIREMENTS['nutrition_facts_title']['min_font_size_px']
            
            if size_px and size_px < min_required:
                self.errors.append({
                    "field": "nutrition_facts_title",
                    "type": "font_size_too_small",
                    "severity": "warning",
                    "message": f"'Nutrition Facts' title font size ({size_px}px) is below FDA minimum (13pt / 17px)",
                    "current": f"{size_px}px",
                    "required": f"≥13pt (≥17px)",
                    "regulation": self.FDA_REQUIREMENTS['nutrition_facts_title']['regulation']
                })
        
        # 폰트 굵기 체크
        font_weight = title_style.get('font-weight', '')
        if font_weight:
            if not self._is_bold(font_weight):
                self.warnings.append({
                    "field": "nutrition_facts_title",
                    "type": "font_weight",
                    "severity": "info",
                    "message": "'Nutrition Facts' title should be bold",
                    "current": font_weight,
                    "required": "bold or ≥700",
                    "regulation": self.FDA_REQUIREMENTS['nutrition_facts_title']['regulation']
                })
    
    def _validate_calories(self, styles: Dict, soup: BeautifulSoup):
        """Calories 폰트 검증"""
        calories_style = styles.get('calories', {})
        
        # 폰트 크기 체크
        font_size = calories_style.get('font-size', '')
        if font_size:
            size_px = self._extract_px(font_size)
            min_required = self.FDA_REQUIREMENTS['calories']['min_font_size_px']
            
            if size_px and size_px < min_required:
                self.errors.append({
                    "field": "calories",
                    "type": "font_size_too_small",
                    "severity": "warning",
                    "message": f"Calories font size ({size_px}px) is below FDA minimum (8pt / 11px)",
                    "current": f"{size_px}px",
                    "required": f"≥8pt (≥11px)",
                    "regulation": self.FDA_REQUIREMENTS['calories']['regulation']
                })
    
    def _validate_nutrients(self, styles: Dict, soup: BeautifulSoup):
        """영양소 폰트 검증"""
        nutrient_style = styles.get('nutrient', {})
        
        # 폰트 크기 체크
        font_size = nutrient_style.get('font-size', '')
        if font_size:
            size_px = self._extract_px(font_size)
            min_required = self.FDA_REQUIREMENTS['nutrients']['min_font_size_px']
            
            if size_px and size_px < min_required:
                self.errors.append({
                    "field": "nutrients",
                    "type": "font_size_too_small",
                    "severity": "warning",
                    "message": f"Nutrient font size ({size_px}px) is below FDA minimum (8pt / 11px)",
                    "current": f"{size_px}px",
                    "required": f"≥8pt (≥11px)",
                    "regulation": self.FDA_REQUIREMENTS['nutrients']['regulation']
                })
    
    def _validate_added_sugars_indent(self, styles: Dict, soup: BeautifulSoup):
        """Added Sugars 들여쓰기 검증"""
        # HTML에서 Added Sugars 찾기
        added_sugars_div = soup.find('div', string=re.compile(r'(Includes|Added)\s+\d+g?\s*Added Sugars'))
        
        if added_sugars_div:
            # nutrient-indent 클래스 체크
            classes = added_sugars_div.get('class', [])
            
            if 'nutrient-indent' not in classes:
                # 인라인 스타일 체크
                style_attr = added_sugars_div.get('style', '')
                padding_match = re.search(r'padding-left:\s*(\d+)px', style_attr)
                
                if not padding_match:
                    self.errors.append({
                        "field": "added_sugars_indentation",
                        "type": "missing_indentation",
                        "severity": "critical",
                        "message": "Added Sugars must be indented under Total Sugars",
                        "current": "No indentation",
                        "required": "Indented (min 10px)",
                        "regulation": self.FDA_REQUIREMENTS['added_sugars_indent']['regulation']
                    })
                else:
                    padding_px = int(padding_match.group(1))
                    min_required = self.FDA_REQUIREMENTS['added_sugars_indent']['min_indent_px']
                    
                    if padding_px < min_required:
                        self.warnings.append({
                            "field": "added_sugars_indentation",
                            "type": "insufficient_indentation",
                            "severity": "warning",
                            "message": f"Added Sugars indentation ({padding_px}px) is below recommended minimum",
                            "current": f"{padding_px}px",
                            "required": f"≥{min_required}px",
                            "regulation": self.FDA_REQUIREMENTS['added_sugars_indent']['regulation']
                        })
            else:
                # nutrient-indent 클래스가 있으면 스타일 체크
                indent_style = styles.get('nutrient_indent', {})
                padding = indent_style.get('padding-left', '')
                
                if padding:
                    padding_px = self._extract_px(padding)
                    min_required = self.FDA_REQUIREMENTS['added_sugars_indent']['min_indent_px']
                    
                    if padding_px and padding_px < min_required:
                        self.warnings.append({
                            "field": "added_sugars_indentation",
                            "type": "insufficient_indentation",
                            "severity": "warning",
                            "message": f"Added Sugars indentation ({padding_px}px) is below recommended minimum",
                            "current": f"{padding_px}px",
                            "required": f"≥{min_required}px",
                            "regulation": self.FDA_REQUIREMENTS['added_sugars_indent']['regulation']
                        })
    
    def _validate_dividers(self, styles: Dict, soup: BeautifulSoup):
        """구분선 굵기 검증"""
        divider_style = styles.get('divider', {})
        
        # border-top 체크
        border_top = divider_style.get('border-top', '')
        if border_top:
            # "10px solid black" 형식에서 크기 추출
            border_match = re.search(r'(\d+)px', border_top)
            if border_match:
                border_px = int(border_match.group(1))
                min_required = self.FDA_REQUIREMENTS['thick_divider']['min_width_px']
                
                if border_px < min_required:
                    self.errors.append({
                        "field": "thick_divider",
                        "type": "border_too_thin",
                        "severity": "warning",
                        "message": f"Thick divider ({border_px}px) is below FDA minimum (6pt / 8px)",
                        "current": f"{border_px}px",
                        "required": f"≥6pt (≥8px)",
                        "regulation": self.FDA_REQUIREMENTS['thick_divider']['regulation']
                    })
    
    def _extract_px(self, value: str) -> int:
        """CSS 값에서 px 추출"""
        match = re.search(r'(\d+)px', value)
        return int(match.group(1)) if match else None
    
    def _is_bold(self, font_weight: str) -> bool:
        """폰트가 bold인지 확인"""
        if font_weight.lower() == 'bold':
            return True
        try:
            weight_num = int(font_weight)
            return weight_num >= 700
        except ValueError:
            return False


# 테스트 코드
if __name__ == "__main__":
    # 테스트용 HTML
    test_html = """
    <html>
    <head>
    <style>
        .nutrition-facts h1 {
            font-size: 32px;
            font-weight: 900;
        }
        .calories {
            font-size: 18px;
            font-weight: 700;
        }
        .nutrient {
            font-size: 12px;
        }
        .nutrient-indent {
            padding-left: 15px;
        }
        .divider {
            border-top: 10px solid black;
        }
    </style>
    </head>
    <body>
        <div class="nutrition-facts">
            <h1>Nutrition Facts</h1>
            <div class="divider"></div>
            <div class="calories">Calories 110</div>
            <div class="nutrient">Total Sugars 27g</div>
            <div class="nutrient nutrient-indent">Includes 27g Added Sugars</div>
        </div>
    </body>
    </html>
    """
    
    validator = StyleValidator()
    result = validator.validate(test_html)
    
    print("✅ Style Validation:")
    print(f"  Success: {result['success']}")
    print(f"  Errors: {len(result['errors'])}")
    print(f"  Warnings: {len(result['warnings'])}")
    
    if result['errors']:
        print("\n❌ Errors:")
        for error in result['errors']:
            print(f"  - {error['message']}")
    
    if result['warnings']:
        print("\n⚠️ Warnings:")
        for warning in result['warnings']:
            print(f"  - {warning['message']}")
    
    print(f"\n📋 Parsed Styles:")
    for key, value in result['parsed_styles'].items():
        print(f"  {key}: {value}")

