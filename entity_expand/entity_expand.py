# UMLS Entity Expander - REST API-based expansion
# Uses UMLS REST API instead of local RRF files
# Requires UMLS API key from https://uts.nlm.nih.gov/uts/signup-login

import json
import os
import requests
import time
import sys
from typing import List, Dict, Any
from datetime import datetime

# 添加当前目录到sys.path以支持导入
current_dir = os.path.dirname(os.path.abspath(__file__))
if current_dir not in sys.path:
    sys.path.insert(0, current_dir)

# 导入deduper
try:
    from deduper import Deduper
except ImportError as e:
    print(f"Error importing Deduper: {e}")
    print(f"Current directory: {current_dir}")
    print(f"Files in directory: {os.listdir(current_dir)}")
    raise


class UMLSAPIClient:
    """
    UMLS REST API Client for accessing UMLS knowledge base
    """
    
    def __init__(self, api_key: str = None):
        """
        Initialize UMLS API Client
        
        Args:
            api_key: UMLS API key (if None, uses built-in default)
        """
        self.api_key = api_key or "4d16e96f-1cd1-4b60-9c73-9c387fc0b5f0"
        
        self.base_url = "https://uts-ws.nlm.nih.gov/rest"
        self.auth_endpoint = "https://utslogin.nlm.nih.gov/cas/v1/api-key"
        self.version = "current"
        self.session = requests.Session()
        self.session.headers.update({
            'Content-Type': 'application/json',
            'User-Agent': 'UMLS-Entity-Expander/1.0'
        })
        
        # Rate limiting
        self.request_delay = 0.1  # 100ms between requests
        self.last_request_time = 0
        
        # Get TGT ticket for authentication (reusable)
        self.tgt_ticket = self._get_tgt_ticket()
    
    def _get_tgt_ticket(self) -> str:
        """Get TGT ticket for UMLS API authentication (reusable)"""
        try:
            params = {
                'apikey': self.api_key,
                'service': 'http://umlsks.nlm.nih.gov'
            }
            response = requests.post(self.auth_endpoint, data=params, timeout=10)
            response.raise_for_status()
            
            # Extract TGT ticket from HTML response
            ticket_response = response.text.strip()
            
            # Look for TGT ticket in the HTML form action
            import re
            ticket_match = re.search(r'TGT-[^"]*', ticket_response)
            if ticket_match:
                tgt_ticket = ticket_match.group(0)
                print(f"Got TGT ticket: {tgt_ticket}")
                return tgt_ticket
            else:
                print(f"Failed to extract TGT from response: {ticket_response[:200]}...")
                return ""
                
        except Exception as e:
            print(f"Error getting TGT ticket: {e}")
            return ""
    
    def _get_service_ticket(self) -> str:
        """Get fresh service ticket for each API call using TGT"""
        if not self.tgt_ticket:
            print("No TGT ticket available")
            return ""
            
        try:
            # Get service ticket using the TGT
            service_url = f"https://utslogin.nlm.nih.gov/cas/v1/api-key/{self.tgt_ticket}"
            service_params = {'service': 'http://umlsks.nlm.nih.gov'}
            
            service_response = requests.post(service_url, data=service_params, timeout=10)
            service_response.raise_for_status()
            
            service_ticket = service_response.text.strip()
            return service_ticket
            
        except Exception as e:
            print(f"Error getting service ticket: {e}")
            return ""
    
    def _make_request(self, endpoint: str, params: dict = None) -> dict:
        """
        Make authenticated request to UMLS API with rate limiting
        
        Args:
            endpoint: API endpoint
            params: Query parameters
            
        Returns:
            API response as dictionary
        """
        # Rate limiting
        current_time = time.time()
        time_since_last = current_time - self.last_request_time
        if time_since_last < self.request_delay:
            time.sleep(self.request_delay - time_since_last)
        
        if params is None:
            params = {}
        
        # Get fresh service ticket for each request
        service_ticket = self._get_service_ticket()
        if service_ticket:
            params['ticket'] = service_ticket
        else:
            # Fallback to API key if service ticket fails
            params['apikey'] = self.api_key
        
        try:
            url = f"{self.base_url}/{endpoint}"
            response = self.session.get(url, params=params, timeout=10)
            response.raise_for_status()
            
            self.last_request_time = time.time()
            return response.json()
            
        except requests.exceptions.RequestException as e:
            print(f"UMLS API request failed: {e}")
            return {}
    
    def get_concept_info(self, cui: str) -> dict:
        """Get basic concept information"""
        endpoint = f"content/{self.version}/CUI/{cui}"
        return self._make_request(endpoint)
    
    def get_concept_atoms(self, cui: str, language: str = "ENG") -> dict:
        """Get concept atoms (terms/synonyms)"""
        endpoint = f"content/{self.version}/CUI/{cui}/atoms"
        params = {"language": language, "pageSize": 100}
        return self._make_request(endpoint, params)
    
    def get_concept_relations(self, cui: str) -> dict:
        """Get concept relationships"""
        endpoint = f"content/{self.version}/CUI/{cui}/relations"
        params = {"pageSize": 100}
        return self._make_request(endpoint, params)
    
    def search_concepts(self, query: str, source: str = None) -> dict:
        """Search for concepts"""
        endpoint = f"search/{self.version}"
        params = {
            "string": query,
            "pageSize": 25
        }
        if source:
            params["sabs"] = source
        return self._make_request(endpoint, params)


class EntityExpander:
    """
    UMLS REST API-based Entity Expander
    Performs semantic expansion using UMLS REST API
    """
    
    def __init__(self, api_key: str = None, umls_rl_config_path: str = "UMLS_RL.json"):
        """
        Initialize Entity Expander with UMLS API client
        
        Args:
            api_key: UMLS API key (if None, uses UMLS_API_KEY env var)
            umls_rl_config_path: Path to UMLS_RL.json configuration file
        """
        try:
            self.umls_client = UMLSAPIClient(api_key)
            self.api_available = True
            print("UMLS API client initialized successfully")
        except ValueError as e:
            print(f"Warning: {e}")
            self.umls_client = None
            self.api_available = False
        
        self.umls_rl_config_path = umls_rl_config_path
        self.expansion_strategies = {}
        
        # 初始化去重器
        self.deduper = Deduper()
        
        # Load UMLS_RL configuration
        self._load_expansion_strategies()
    
    def _load_expansion_strategies(self):
        """Load expansion strategies from UMLS_RL.json"""
        try:
            with open(self.umls_rl_config_path, 'r', encoding='utf-8') as f:
                self.expansion_strategies = json.load(f)
            print(f"Loaded expansion strategies from {self.umls_rl_config_path}")
        except Exception as e:
            print(f"Warning: Failed to load expansion strategies: {e}")
            # Fallback to default strategies
            self.expansion_strategies = {
                "synonym_expansion": {
                    "relation_types": [
                        {"REL": "SY", "RELA": None},
                        {"REL": "RO", "RELA": "same_as"},
                        {"REL": "RO", "RELA": "mapped_to"}
                    ]
                },
                "hierarchical_expansion": {
                    "relation_types": [
                        {"REL": "PAR", "RELA": None},
                        {"REL": "CHD", "RELA": None},
                        {"REL": "RO", "RELA": "isa"}
                    ]
                },
                "relational_path_expansion": {
                    "relation_types": [
                        {"REL": "RO", "RELA": "treated_by"},
                        {"REL": "RO", "RELA": "may_treat"},
                        {"REL": "RO", "RELA": "has_treatment"},
                        {"REL": "RO", "RELA": "has_finding"},
                        {"REL": "RO", "RELA": "has_sign_or_symptom"},
                        {"REL": "RO", "RELA": "caused_by"},
                        {"REL": "RO", "RELA": "has_location"}
                    ]
                }
            }
    
    def expand_entities(self, entities: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
        """
        Expand a collection of entities using UMLS REST API
        
        Args:
            entities: List of entities with CUI information
            
        Returns:
            Dictionary with four categories of entities:
            - original_query_concepts: Original entities from query
            - synonym_expansion: Synonyms using UMLS_RL strategy
            - hierarchical_expansion: Hierarchical relations using UMLS_RL strategy
            - relational_path_expansion: Semantic relations using UMLS_RL strategy
        """
        if not self.api_available:
            print("Warning: UMLS API not available. Using fallback expansion.")
            return self._expand_entities_fallback(entities)
        
        result = {
            "original_query_concepts": [],
            "synonym_expansion": [],
            "hierarchical_expansion": [],
            "relational_path_expansion": []
        }
        
        # 重置去重器以开始新的扩展会话
        self.deduper.reset()
        
        # Add original entities
        for entity in entities:
            result["original_query_concepts"].append({
                'cui': entity['cuis'][0]['cui'] if entity.get('cuis') else 'unknown',
                'text': entity['text'],
                'relation_type': 'original',
                'expansion_type': 'original_query_concepts',
                'source': 'query'
            })
            
            # Get CUIs from entity
            cuis = []
            if 'cuis' in entity:
                cuis = [cui_info['cui'] for cui_info in entity['cuis']]
            elif 'cui' in entity:
                cuis = [entity['cui']]
            
            # Expand each CUI using UMLS API
            for cui in cuis:
                try:
                    expanded_concepts = self._expand_single_cui_api(cui)
                    result["synonym_expansion"].extend(expanded_concepts["synonym_expansion"])
                    result["hierarchical_expansion"].extend(expanded_concepts["hierarchical_expansion"])
                    result["relational_path_expansion"].extend(expanded_concepts["relational_path_expansion"])
                except Exception as e:
                    print(f"Warning: Failed to expand CUI {cui}: {e}")
                    continue
        
        return result
    
    def _expand_single_cui_api(self, cui: str) -> Dict[str, List[Dict[str, Any]]]:
        """
        Expand a single CUI using UMLS REST API
        
        Args:
            cui: Target CUI
            
        Returns:
            Dictionary with three expansion categories
        """
        result = {
            "synonym_expansion": [],
            "hierarchical_expansion": [],
            "relational_path_expansion": []
        }
        
        # Get synonyms using UMLS API
        result["synonym_expansion"] = self._get_synonyms_api(cui)
        
        # Get hierarchical relations using UMLS API
        result["hierarchical_expansion"] = self._get_hierarchical_relations_api(cui)
        
        # Get semantic relations using UMLS API
        result["relational_path_expansion"] = self._get_semantic_relations_api(cui)
        
        return result
    
    def _get_synonyms_api(self, cui: str) -> List[Dict[str, Any]]:
        """Get synonyms using UMLS REST API with deduplication and filtering"""
        synonyms = []
        
        try:
            # Get concept atoms (terms/synonyms)
            atoms_response = self.umls_client.get_concept_atoms(cui)
            
            if 'result' in atoms_response:
                for atom in atoms_response['result']:
                    if atom.get('language') == 'ENG' and atom.get('name'):
                        # 应用质量过滤
                        if not self.deduper.is_good_atom(atom):
                            continue
                            
                        # 检查是否重复
                        if self.deduper.is_duplicate(cui, atom['name'], 'synonym_expansion'):
                            continue
                            
                        synonym_item = {
                            'cui': cui,
                            'text': atom['name'],
                            'relation_type': 'synonym',
                            'expansion_type': 'synonym_expansion',
                            'source': 'umls_api_atoms',
                            'atom_data': atom  # 保存原始atom数据用于质量评分
                        }
                        synonyms.append(synonym_item)
                        
                        # 标记为已见过
                        self.deduper.add_seen(cui, atom['name'], 'synonym_expansion')
            
            # Get synonym relations
            relations_response = self.umls_client.get_concept_relations(cui)
            
            if 'result' in relations_response:
                synonym_strategies = self.expansion_strategies.get("synonym_expansion", {}).get("relation_types", [])
                
                for relation in relations_response['result']:
                    rel_type = relation.get('relationLabel', '')
                    rela_type = relation.get('additionalRelationLabel', '')
                    related_cui = relation.get('relatedId', '')
                    
                    # Check if this relation matches our synonym strategies
                    for strategy in synonym_strategies:
                        if (strategy.get("REL") == rel_type and 
                            (strategy.get("RELA") is None or strategy.get("RELA") == rela_type)):
                            
                            # Get name for related CUI with filtering
                            related_name, related_atom_data = self._get_concept_name_with_filtering_api(related_cui)
                            if related_name:
                                # 检查是否重复
                                if self.deduper.is_duplicate(related_cui, related_name, 'synonym_expansion'):
                                    continue
                                    
                                synonym_item = {
                                    'cui': related_cui,
                                    'text': related_name,
                                    'relation_type': rela_type if rela_type else 'synonym',
                                    'expansion_type': 'synonym_expansion',
                                    'source': 'umls_api_relations',
                                    'atom_data': related_atom_data  # 保存原始atom数据用于质量评分
                                }
                                synonyms.append(synonym_item)
                                
                                # 标记为已见过
                                self.deduper.add_seen(related_cui, related_name, 'synonym_expansion')
            
        except Exception as e:
            print(f"Error getting synonyms for {cui}: {e}")
        
        # 应用去重过滤，保留质量更高的版本
        return self.deduper.filter_duplicates(synonyms)
    
    def _get_hierarchical_relations_api(self, cui: str) -> List[Dict[str, Any]]:
        """Get hierarchical relations using UMLS REST API with deduplication and filtering"""
        hierarchical_relations = []
        
        try:
            relations_response = self.umls_client.get_concept_relations(cui)
            
            if 'result' in relations_response:
                hierarchical_strategies = self.expansion_strategies.get("hierarchical_expansion", {}).get("relation_types", [])
                
                for relation in relations_response['result']:
                    rel_type = relation.get('relationLabel', '')
                    rela_type = relation.get('additionalRelationLabel', '')
                    related_cui = relation.get('relatedId', '')
                    
                    # Check if this relation matches our hierarchical strategies
                    for strategy in hierarchical_strategies:
                        if (strategy.get("REL") == rel_type and 
                            (strategy.get("RELA") is None or strategy.get("RELA") == rela_type)):
                            
                            # Extract CUI from relatedId (handle URL format)
                            if related_cui.startswith('http'):
                                # Extract just the identifier for CUI field
                                cui_parts = related_cui.split('/')
                                actual_cui = cui_parts[-1] if len(cui_parts) > 0 else related_cui
                            else:
                                actual_cui = related_cui
                            
                            # Get name for related concept with filtering
                            related_name, related_atom_data = self._get_concept_name_with_filtering_api(related_cui)
                            if related_name:
                                # 检查是否重复
                                if self.deduper.is_duplicate(actual_cui, related_name, 'hierarchical_expansion'):
                                    continue
                                    
                                relation_type = 'parent' if rel_type == 'PAR' else 'child' if rel_type == 'CHD' else rela_type
                                hierarchical_item = {
                                    'cui': actual_cui,  # Use clean identifier
                                    'text': related_name,
                                    'relation_type': relation_type,
                                    'expansion_type': 'hierarchical_expansion',
                                    'source': 'umls_api_relations',
                                    'atom_data': related_atom_data  # 保存原始atom数据用于质量评分
                                }
                                hierarchical_relations.append(hierarchical_item)
                                
                                # 标记为已见过
                                self.deduper.add_seen(actual_cui, related_name, 'hierarchical_expansion')
        
        except Exception as e:
            print(f"Error getting hierarchical relations for {cui}: {e}")
        
        # 应用去重过滤，保留质量更高的版本
        return self.deduper.filter_duplicates(hierarchical_relations)
    
    def _get_semantic_relations_api(self, cui: str) -> List[Dict[str, Any]]:
        """Get semantic relations using UMLS REST API with deduplication and filtering"""
        semantic_relations = []
        
        try:
            relations_response = self.umls_client.get_concept_relations(cui)
            
            if 'result' in relations_response:
                relational_strategies = self.expansion_strategies.get("relational_path_expansion", {}).get("relation_types", [])
                
                for relation in relations_response['result']:
                    rel_type = relation.get('relationLabel', '')
                    rela_type = relation.get('additionalRelationLabel', '')
                    related_cui = relation.get('relatedId', '')
                    
                    # Check if this relation matches our relational path strategies
                    for strategy in relational_strategies:
                        if (strategy.get("REL") == rel_type and 
                            strategy.get("RELA") == rela_type):
                            
                            # Extract CUI from relatedId (handle URL format)
                            if related_cui.startswith('http'):
                                # Extract just the identifier for CUI field
                                cui_parts = related_cui.split('/')
                                actual_cui = cui_parts[-1] if len(cui_parts) > 0 else related_cui
                            else:
                                actual_cui = related_cui
                            
                            # Get name for related concept with filtering
                            related_name, related_atom_data = self._get_concept_name_with_filtering_api(related_cui)
                            if related_name:
                                # 检查是否重复
                                if self.deduper.is_duplicate(actual_cui, related_name, 'relational_path_expansion'):
                                    continue
                                    
                                semantic_item = {
                                    'cui': actual_cui,  # Use clean identifier
                                    'text': related_name,
                                    'relation_type': rela_type,
                                    'expansion_type': 'relational_path_expansion',
                                    'source': 'umls_api_relations',
                                    'atom_data': related_atom_data  # 保存原始atom数据用于质量评分
                                }
                                semantic_relations.append(semantic_item)
                                
                                # 标记为已见过
                                self.deduper.add_seen(actual_cui, related_name, 'relational_path_expansion')
        
        except Exception as e:
            print(f"Error getting semantic relations for {cui}: {e}")
        
        # 应用去重过滤，保留质量更高的版本
        return self.deduper.filter_duplicates(semantic_relations)
    
    def _get_concept_name_with_filtering_api(self, cui_or_url: str) -> tuple[str, dict]:
        """
        Get preferred concept name using UMLS REST API with SAB/TTY filtering
        
        Returns:
            tuple: (concept_name, atom_data) or ("", {}) if not found or filtered out
        """
        try:
            # Handle both CUI and URL formats
            if cui_or_url.startswith('http'):
                # Extract the actual identifier from URL
                parts = cui_or_url.split('/')
                if len(parts) >= 2:
                    identifier = parts[-1]  # Get the last part
                    identifier_type = parts[-2]  # Get the type
                    
                    if identifier_type == 'CUI':
                        # Direct CUI lookup
                        concept_response = self.umls_client.get_concept_info(identifier)
                        if 'result' in concept_response:
                            concept_name = concept_response['result'].get('name', '')
                            # 创建模拟atom数据用于过滤
                            atom_data = {
                                'name': concept_name,
                                'rootSource': concept_response['result'].get('rootSource', ''),
                                'termType': concept_response['result'].get('termType', '')
                            }
                            if self.deduper.is_good_atom(atom_data):
                                return concept_name, atom_data
                    elif identifier_type == 'AUI':
                        # AUI lookup - use different endpoint
                        endpoint = f"content/{self.umls_client.version}/AUI/{identifier}"
                        concept_response = self.umls_client._make_request(endpoint)
                        if 'result' in concept_response:
                            concept_name = concept_response['result'].get('name', '')
                            atom_data = {
                                'name': concept_name,
                                'rootSource': concept_response['result'].get('rootSource', ''),
                                'termType': concept_response['result'].get('termType', '')
                            }
                            if self.deduper.is_good_atom(atom_data):
                                return concept_name, atom_data
                
                return "", {}
            else:
                # Simple CUI format
                concept_response = self.umls_client.get_concept_info(cui_or_url)
                
                if 'result' in concept_response:
                    concept_name = concept_response['result'].get('name', '')
                    atom_data = {
                        'name': concept_name,
                        'rootSource': concept_response['result'].get('rootSource', ''),
                        'termType': concept_response['result'].get('termType', '')
                    }
                    if self.deduper.is_good_atom(atom_data):
                        return concept_name, atom_data
                
                return "", {}
            
        except Exception as e:
            print(f"Error getting concept name for {cui_or_url}: {e}")
            return "", {}
    
    def _get_concept_name_api(self, cui_or_url: str) -> str:
        """Get preferred concept name using UMLS REST API"""
        try:
            # Handle both CUI and URL formats
            if cui_or_url.startswith('http'):
                # Extract the actual identifier from URL
                # URLs like: https://uts-ws.nlm.nih.gov/rest/content/2025AA/AUI/A32453507
                # or: https://uts-ws.nlm.nih.gov/rest/content/2025AA/source/SNOMEDCT_US/722206009
                parts = cui_or_url.split('/')
                if len(parts) >= 2:
                    identifier = parts[-1]  # Get the last part (A32453507, 722206009, etc.)
                    identifier_type = parts[-2]  # Get the type (AUI, source, CUI, etc.)
                    
                    if identifier_type == 'CUI':
                        # Direct CUI lookup
                        concept_response = self.umls_client.get_concept_info(identifier)    
                    elif identifier_type == 'AUI':
                        # AUI lookup - use different endpoint
                        endpoint = f"content/{self.umls_client.version}/AUI/{identifier}"
                        concept_response = self.umls_client._make_request(endpoint)
                    else:
                        # For source-based IDs, try to extract meaningful name
                        return f"{identifier_type}_{identifier}"
                        
                    if 'result' in concept_response:
                        return concept_response['result'].get('name', f"Unknown_{identifier}")
                    
                return f"Unknown_{cui_or_url.split('/')[-1]}"
            else:
                # Simple CUI format
                concept_response = self.umls_client.get_concept_info(cui_or_url)
                
                if 'result' in concept_response:
                    return concept_response['result'].get('name', f"Unknown_{cui_or_url}")
                
                return f"Unknown_{cui_or_url}"
            
        except Exception as e:
            print(f"Error getting concept name for {cui_or_url}: {e}")
            return f"Unknown_{cui_or_url.split('/')[-1] if '/' in cui_or_url else cui_or_url}"
    
    def _expand_entities_fallback(self, entities: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
        """
        Fallback expansion when UMLS API is not available
        Uses simple heuristics based on entity text
        """
        result = {
            "original_query_concepts": [],
            "synonym_expansion": [],
            "hierarchical_expansion": [],
            "relational_path_expansion": []
        }
        
        for entity in entities:
            # Add original entity
            result["original_query_concepts"].append({
                'cui': entity['cuis'][0]['cui'] if entity.get('cuis') else 'unknown',
                'text': entity['text'],
                'relation_type': 'original',
                'expansion_type': 'original_query_concepts',
                'source': 'fallback'
            })
            
            # Add simple synonyms based on patterns
            text_lower = entity['text'].lower()
            if 'diabetes' in text_lower:
                result["synonym_expansion"].append({
                    'cui': 'C0011849',
                    'text': 'diabetes mellitus',
                    'relation_type': 'synonym',
                    'expansion_type': 'synonym_expansion',
                    'source': 'fallback'
                })
            elif 'headache' in text_lower:
                result["synonym_expansion"].append({
                    'cui': 'C0018681',
                    'text': 'cephalgia',
                    'relation_type': 'synonym',
                    'expansion_type': 'synonym_expansion',
                    'source': 'fallback'
                })
            elif 'fever' in text_lower:
                result["synonym_expansion"].append({
                    'cui': 'C0015967',
                    'text': 'pyrexia',
                    'relation_type': 'synonym',
                    'expansion_type': 'synonym_expansion',
                    'source': 'fallback'
                })
        
        return result
    
    def process_entities(self, entities: List[Dict[str, Any]], save_to_file: bool = True, output_file: str = "C_0.json") -> Dict[str, Any]:
        """
        Process entities and return structured output using UMLS REST API
        
        Args:
            entities: List of entities from entity linking
            save_to_file: Whether to save results to file
            output_file: Output file name (default: C_0.json)
            
        Returns:
            Structured output with expanded entities in four categories
        """
        expanded_entities = self.expand_entities(entities)
        
        # Calculate statistics
        total_count = sum(len(category) for category in expanded_entities.values())
        
        result = {
            "original_query_concepts": expanded_entities["original_query_concepts"],
            "synonym_expansion": expanded_entities["synonym_expansion"],
            "hierarchical_expansion": expanded_entities["hierarchical_expansion"],
            "relational_path_expansion": expanded_entities["relational_path_expansion"],
            "expansion_statistics": {
                "original_count": len(expanded_entities["original_query_concepts"]),
                "synonym_count": len(expanded_entities["synonym_expansion"]),
                "hierarchical_count": len(expanded_entities["hierarchical_expansion"]),
                "relational_path_count": len(expanded_entities["relational_path_expansion"]),
                "total_expanded_count": total_count
            },
            "expansion_method": "umls_api" if self.api_available else "fallback",
            "umls_api_available": self.api_available,
            "timestamp": datetime.now().isoformat()
        }
        
        # Save to file if requested
        if save_to_file:
            try:
                with open(output_file, 'w', encoding='utf-8') as f:
                    json.dump(result, f, indent=2, ensure_ascii=False)
                print(f"Entity expansion results saved to: {output_file}")
            except Exception as e:
                print(f"Warning: Failed to save results to {output_file}: {e}")
        
        return result


def main():
    """Main function for testing"""
    import argparse
    
    parser = argparse.ArgumentParser(description='UMLS API Entity Expander')
    parser.add_argument('--apikey', type=str, help='UMLS API key')
    parser.add_argument('--cui', type=str, help='CUI to expand (for testing)')
    
    args = parser.parse_args()
    
    try:
        expander = EntityExpander(api_key=args.apikey)
        
        if args.cui:
            # Test with single CUI
            test_entities = [{
                "text": "test_entity",
                "label": "TEST",
                "cuis": [{"cui": args.cui, "score": 0.9}]
            }]
            
            result = expander.process_entities(test_entities)
            print("UMLS API Entity Expansion Results:")
            print("=" * 50)
            print(json.dumps(result, indent=2, ensure_ascii=False))
        else:
            print("Usage: python entity_expand_api.py --apikey YOUR_API_KEY --cui C0011849")
            print("Get your API key from: https://uts.nlm.nih.gov/uts/signup-login")
    
    except Exception as e:
        print(f"Error: {e}")
        print("Make sure to set UMLS_API_KEY environment variable or provide --apikey argument")


if __name__ == "__main__":
    main()