import unicodedata
import re
from typing import Dict, Set, List, Tuple, Optional, Any


class Deduper:
    """
    UMLS实体去重器
    使用 (标准化CUI, 标准化文本, 扩展类型) 作为去重key
    """
    
    def __init__(self):
        """初始化去重器"""
        self.seen_keys: Set[Tuple[str, str, str]] = set()
        
        # SAB 白名单
        self.sab_whitelist = {
            "SNOMEDCT_US", "MSH", "RXNORM", "HPO", "ICD10CM", "LNC"
        }
        
        # TTY 白名单
        self.tty_whitelist = {
            "PT", "PN", "MH", "FN", "SY"
        }
    
    def normalize_text(self, text: str) -> str:
        """
        文本标准化处理
        - Unicode NFKC规范化
        - casefold()转小写
        - 去除多余空格
        - 统一符号处理
        """
        if not text:
            return ""
        
        # Unicode NFKC规范化
        text = unicodedata.normalize('NFKC', text)
        
        # casefold()处理
        text = text.casefold()
        
        # 去除多余空格
        text = re.sub(r'\s+', ' ', text.strip())
        
        # 统一符号处理
        # 统一引号
        text = re.sub(r'[''"]', "'", text)
        text = re.sub(r'["""]', '"', text)
        
        # 统一破折号
        text = re.sub(r'[–—−]', '-', text)
        
        # 统一省略号
        text = re.sub(r'…', '...', text)
        
        return text
    
    def is_good_atom(self, atom_data: Dict[str, Any]) -> bool:
        """
        判断atom是否符合质量要求
        
        Args:
            atom_data: atom数据，包含name, rootSource, termType等字段
            
        Returns:
            bool: 是否通过质量检查
        """
        text = atom_data.get('name', '')
        sab = atom_data.get('rootSource', '')
        tty = atom_data.get('termType', '')
        
        # 检查SAB白名单
        if sab and sab not in self.sab_whitelist:
            return False
        
        # 检查TTY白名单
        if tty and tty not in self.tty_whitelist:
            return False
        
        # 检查文本长度
        if len(text) < 3 or len(text) > 64:
            return False
        
        # 检查符号占比
        if self._symbol_ratio_too_high(text):
            return False
        
        # 检查是否全大写长串
        if self._is_all_caps_long_string(text):
            return False
        
        return True
    
    def _symbol_ratio_too_high(self, text: str) -> bool:
        """检查符号占比是否超过40%"""
        if not text:
            return False
        
        symbol_count = 0
        for char in text:
            if not char.isalnum() and not char.isspace():
                symbol_count += 1
        
        return (symbol_count / len(text)) > 0.4
    
    def _is_all_caps_long_string(self, text: str) -> bool:
        """检查是否为全大写长串（长度>10且全大写）"""
        return len(text) > 10 and text.isupper() and text.isalpha()
    
    def get_quality_score(self, atom_data: Dict[str, Any]) -> int:
        """
        计算atom质量分数，用于保留更高质量的版本
        SAB和TTY优先级越高分数越高
        
        Returns:
            int: 质量分数，越高越好
        """
        sab = atom_data.get('rootSource', '')
        tty = atom_data.get('termType', '')
        
        score = 0
        
        # SAB优先级分数
        sab_scores = {
            "SNOMEDCT_US": 100,
            "MSH": 90,
            "RXNORM": 80,
            "HPO": 70,
            "ICD10CM": 60,
            "LNC": 50
        }
        score += sab_scores.get(sab, 0)
        
        # TTY优先级分数
        tty_scores = {
            "PT": 50,  # Preferred Term
            "PN": 40,  # Preferred Name
            "MH": 30,  # Main Heading
            "FN": 20,  # Full Name
            "SY": 10   # Synonym
        }
        score += tty_scores.get(tty, 0)
        
        return score
    
    def create_dedup_key(self, cui: str, text: str, expansion_type: str) -> Tuple[str, str, str]:
        """
        创建去重key: (标准化CUI, 标准化文本, 扩展类型)
        
        Args:
            cui: 概念唯一标识符
            text: 文本内容
            expansion_type: 扩展类型
            
        Returns:
            去重key元组
        """
        normalized_cui = cui.strip().upper() if cui else ""
        normalized_text = self.normalize_text(text)
        normalized_type = expansion_type.strip().lower() if expansion_type else ""
        
        return (normalized_cui, normalized_text, normalized_type)
    
    def is_duplicate(self, cui: str, text: str, expansion_type: str) -> bool:
        """
        检查是否为重复项
        
        Args:
            cui: 概念唯一标识符
            text: 文本内容
            expansion_type: 扩展类型
            
        Returns:
            bool: 是否重复
        """
        key = self.create_dedup_key(cui, text, expansion_type)
        return key in self.seen_keys
    
    def add_seen(self, cui: str, text: str, expansion_type: str):
        """
        将项目标记为已见过
        
        Args:
            cui: 概念唯一标识符
            text: 文本内容
            expansion_type: 扩展类型
        """
        key = self.create_dedup_key(cui, text, expansion_type)
        self.seen_keys.add(key)
    
    def filter_duplicates(self, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        过滤重复项，保留质量更高的版本
        
        Args:
            items: 待过滤的项目列表
            
        Returns:
            去重后的项目列表
        """
        if not items:
            return []
        
        # 按去重key分组
        groups: Dict[Tuple[str, str, str], List[Dict[str, Any]]] = {}
        
        for item in items:
            cui = item.get('cui', '')
            text = item.get('text', '')
            expansion_type = item.get('expansion_type', '')
            
            key = self.create_dedup_key(cui, text, expansion_type)
            if key not in groups:
                groups[key] = []
            groups[key].append(item)
        
        # 从每组中选择质量最高的项目
        result = []
        for group_items in groups.values():
            if len(group_items) == 1:
                result.append(group_items[0])
            else:
                # 选择质量分数最高的项目
                best_item = max(group_items, key=self.get_quality_score)
                result.append(best_item)
        
        return result
    
    def reset(self):
        """重置去重器状态"""
        self.seen_keys.clear()