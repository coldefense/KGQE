# UMLS Entity Expander - Local SQLite Database Version
# Uses local UMLS Metathesaurus SQLite database instead of REST API
# Requires UMLS Metathesaurus data loaded into SQLite database

import json
import os
import sqlite3
import time
import sys
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime
from contextlib import contextmanager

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


class UMLSLocalDatabase:
    """
    UMLS Local SQLite Database Client for accessing UMLS knowledge base
    """
    
    def __init__(self, db_path: str = "/mnt/29T_HardDisk/chengrongfeng_private/dataset/umlsForQE.db"):
        """
        Initialize UMLS Local Database Client
        
        Args:
            db_path: Path to SQLite database file containing UMLS data
        """
        self.db_path = db_path
        
        # Check if database exists
        if not os.path.exists(db_path):
            raise FileNotFoundError(f"UMLS database not found at: {db_path}")
        
        # Test connection
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                # Check if main tables exist
                cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='MRCONSO'")
                if not cursor.fetchone():
                    raise ValueError("MRCONSO table not found in database. Please ensure UMLS data is properly loaded.")
                print(f"Successfully connected to UMLS database at: {db_path}")
        except Exception as e:
            raise ConnectionError(f"Failed to connect to UMLS database: {e}")
    
    @contextmanager
    def get_connection(self):
        """Context manager for database connections"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row  # Enable column name access
        try:
            yield conn
        finally:
            conn.close()
    
    def get_concept_info(self, cui: str) -> dict:
        """
        Get basic concept information from MRCONSO
        
        Args:
            cui: Concept Unique Identifier
            
        Returns:
            Dictionary with concept information
        """
        with self.get_connection() as conn:
            cursor = conn.cursor()
            
            # Get preferred term (TTY='PT' or highest ranked term)
            query = """
                SELECT CUI, LAT, TS, STT, ISPREF, STR, SAB, TTY
                FROM MRCONSO
                WHERE CUI = ?
                AND LAT = 'ENG'
                AND SUPPRESS = 'N'
                ORDER BY 
                    CASE WHEN TTY = 'PT' THEN 0 ELSE 1 END,
                    CASE WHEN ISPREF = 'Y' THEN 0 ELSE 1 END,
                    CASE WHEN TS = 'P' THEN 0 ELSE 1 END,
                    CASE WHEN STT = 'PF' THEN 0 ELSE 1 END
                LIMIT 1
            """
            
            cursor.execute(query, (cui,))
            row = cursor.fetchone()
            
            if row:
                return {
                    'result': {
                        'cui': row['CUI'],
                        'name': row['STR'],
                        'rootSource': row['SAB'],
                        'termType': row['TTY']
                    }
                }
            else:
                return {}
    
    def get_concept_atoms(self, cui: str, language: str = "ENG") -> dict:
        """
        Get concept atoms (terms/synonyms) from MRCONSO
        
        Args:
            cui: Concept Unique Identifier
            language: Language code (default: ENG)
            
        Returns:
            Dictionary with atoms/synonyms
        """
        with self.get_connection() as conn:
            cursor = conn.cursor()
            
            query = """
                SELECT DISTINCT CUI, AUI, STR, SAB, TTY, CODE, ISPREF, TS, STT
                FROM MRCONSO
                WHERE CUI = ?
                AND LAT = ?
                AND SUPPRESS = 'N'
                ORDER BY 
                    CASE WHEN ISPREF = 'Y' THEN 0 ELSE 1 END,
                    CASE WHEN TS = 'P' THEN 0 ELSE 1 END,
                    CASE WHEN STT = 'PF' THEN 0 ELSE 1 END
                LIMIT 100
            """
            
            cursor.execute(query, (cui, language))
            rows = cursor.fetchall()
            
            atoms = []
            for row in rows:
                atoms.append({
                    'aui': row['AUI'],
                    'name': row['STR'],
                    'rootSource': row['SAB'],
                    'termType': row['TTY'],
                    'language': language,
                    'code': row['CODE'],
                    'isPref': row['ISPREF'],
                    'ts': row['TS'],
                    'stt': row['STT']
                })
            
            return {'result': atoms}
    
    def get_concept_relations(self, cui: str) -> dict:
        """
        Get concept relationships from MRREL
        
        Args:
            cui: Concept Unique Identifier
            
        Returns:
            Dictionary with relationships
        """
        with self.get_connection() as conn:
            cursor = conn.cursor()
            
            # Get relationships where this CUI is the source
            query = """
                SELECT CUI1, REL, RELA, CUI2, SAB, RG
                FROM MRREL
                WHERE CUI1 = ?
                AND CUI1 != CUI2
                AND SUPPRESS = 'N'
                LIMIT 200
            """
            
            cursor.execute(query, (cui,))
            rows = cursor.fetchall()
            
            relations = []
            for row in rows:
                relations.append({
                    'sourceCui': row['CUI1'],
                    'relationLabel': row['REL'],
                    'additionalRelationLabel': row['RELA'] if row['RELA'] else None,
                    'relatedId': row['CUI2'],
                    'rootSource': row['SAB'],
                    'relationGroup': row['RG']
                })
            
            # Also get inverse relationships (where this CUI is the target)
            query_inverse = """
                SELECT CUI1, REL, RELA, CUI2, SAB, RG
                FROM MRREL
                WHERE CUI2 = ?
                AND CUI1 != CUI2
                AND SUPPRESS = 'N'
                AND REL IN ('CHD', 'PAR')  -- Only get hierarchical inverse relations
                LIMIT 100
            """
            
            cursor.execute(query_inverse, (cui,))
            rows_inverse = cursor.fetchall()
            
            for row in rows_inverse:
                # Invert the relationship direction
                inverted_rel = 'PAR' if row['REL'] == 'CHD' else 'CHD'
                relations.append({
                    'sourceCui': cui,
                    'relationLabel': inverted_rel,
                    'additionalRelationLabel': row['RELA'] if row['RELA'] else None,
                    'relatedId': row['CUI1'],
                    'rootSource': row['SAB'],
                    'relationGroup': row['RG']
                })
            
            return {'result': relations}
    
    def search_concepts(self, query: str, source: str = None) -> dict:
        """
        Search for concepts in MRCONSO
        
        Args:
            query: Search string
            source: Optional source abbreviation to filter by
            
        Returns:
            Dictionary with search results
        """
        with self.get_connection() as conn:
            cursor = conn.cursor()
            
            # Use LIKE for flexible searching
            search_pattern = f"%{query}%"
            
            if source:
                query_sql = """
                    SELECT DISTINCT CUI, STR, SAB, TTY
                    FROM MRCONSO
                    WHERE STR LIKE ?
                    AND SAB = ?
                    AND LAT = 'ENG'
                    AND SUPPRESS = 'N'
                    ORDER BY 
                        CASE WHEN STR = ? THEN 0 ELSE 1 END,
                        LENGTH(STR)
                    LIMIT 25
                """
                cursor.execute(query_sql, (search_pattern, source, query))
            else:
                query_sql = """
                    SELECT DISTINCT CUI, STR, SAB, TTY
                    FROM MRCONSO
                    WHERE STR LIKE ?
                    AND LAT = 'ENG'
                    AND SUPPRESS = 'N'
                    ORDER BY 
                        CASE WHEN STR = ? THEN 0 ELSE 1 END,
                        LENGTH(STR)
                    LIMIT 25
                """
                cursor.execute(query_sql, (search_pattern, query))
            
            rows = cursor.fetchall()
            
            results = []
            for row in rows:
                results.append({
                    'cui': row['CUI'],
                    'name': row['STR'],
                    'rootSource': row['SAB'],
                    'termType': row['TTY']
                })
            
            return {'result': results}


class EntityExpander:
    """
    UMLS Local Database-based Entity Expander
    Performs semantic expansion using local UMLS SQLite database
    """
    
    def __init__(self, db_path: str = "/mnt/29T_HardDisk/chengrongfeng_private/dataset/umlsForQE.db", umls_rl_config_path: str = "UMLS_RL.json"):
        """
        Initialize Entity Expander with UMLS local database
        
        Args:
            db_path: Path to UMLS SQLite database
            umls_rl_config_path: Path to UMLS_RL.json configuration file
        """
        try:
            self.umls_db = UMLSLocalDatabase(db_path)
            self.db_available = True
            print("UMLS local database initialized successfully")
        except Exception as e:
            print(f"Warning: {e}")
            self.umls_db = None
            self.db_available = False
        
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
        Expand a collection of entities using local UMLS database
        
        Args:
            entities: List of entities with CUI information
            
        Returns:
            Dictionary with four categories of entities
        """
        if not self.db_available:
            print("Warning: UMLS database not available. Using fallback expansion.")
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
            
            # Expand each CUI using local database
            for cui in cuis:
                try:
                    expanded_concepts = self._expand_single_cui_db(cui)
                    result["synonym_expansion"].extend(expanded_concepts["synonym_expansion"])
                    result["hierarchical_expansion"].extend(expanded_concepts["hierarchical_expansion"])
                    result["relational_path_expansion"].extend(expanded_concepts["relational_path_expansion"])
                except Exception as e:
                    print(f"Warning: Failed to expand CUI {cui}: {e}")
                    continue
        
        return result
    
    def _expand_single_cui_db(self, cui: str) -> Dict[str, List[Dict[str, Any]]]:
        """
        Expand a single CUI using local database
        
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
        
        # Get synonyms using local database
        result["synonym_expansion"] = self._get_synonyms_db(cui)
        
        # Get hierarchical relations using local database
        result["hierarchical_expansion"] = self._get_hierarchical_relations_db(cui)
        
        # Get semantic relations using local database
        result["relational_path_expansion"] = self._get_semantic_relations_db(cui)
        
        return result
    
    def _get_synonyms_db(self, cui: str) -> List[Dict[str, Any]]:
        """Get synonyms using local database with deduplication and filtering"""
        synonyms = []
        
        try:
            # Get concept atoms (terms/synonyms)
            atoms_response = self.umls_db.get_concept_atoms(cui)
            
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
                            'source': 'umls_local_atoms',
                            'atom_data': atom  # 保存原始atom数据用于质量评分
                        }
                        synonyms.append(synonym_item)
                        
                        # 标记为已见过
                        self.deduper.add_seen(cui, atom['name'], 'synonym_expansion')
            
            # Get synonym relations
            relations_response = self.umls_db.get_concept_relations(cui)
            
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
                            related_name, related_atom_data = self._get_concept_name_with_filtering_db(related_cui)
                            if related_name:
                                # 检查是否重复
                                if self.deduper.is_duplicate(related_cui, related_name, 'synonym_expansion'):
                                    continue
                                    
                                synonym_item = {
                                    'cui': related_cui,
                                    'text': related_name,
                                    'relation_type': rela_type if rela_type else 'synonym',
                                    'expansion_type': 'synonym_expansion',
                                    'source': 'umls_local_relations',
                                    'atom_data': related_atom_data  # 保存原始atom数据用于质量评分
                                }
                                synonyms.append(synonym_item)
                                
                                # 标记为已见过
                                self.deduper.add_seen(related_cui, related_name, 'synonym_expansion')
            
        except Exception as e:
            print(f"Error getting synonyms for {cui}: {e}")
        
        # 应用去重过滤，保留质量更高的版本
        return self.deduper.filter_duplicates(synonyms)
    
    def _get_hierarchical_relations_db(self, cui: str) -> List[Dict[str, Any]]:
        """Get hierarchical relations using local database with deduplication and filtering"""
        hierarchical_relations = []
        
        try:
            relations_response = self.umls_db.get_concept_relations(cui)
            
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
                            
                            # Get name for related concept with filtering
                            related_name, related_atom_data = self._get_concept_name_with_filtering_db(related_cui)
                            if related_name:
                                # 检查是否重复
                                if self.deduper.is_duplicate(related_cui, related_name, 'hierarchical_expansion'):
                                    continue
                                    
                                relation_type = 'parent' if rel_type == 'PAR' else 'child' if rel_type == 'CHD' else rela_type
                                hierarchical_item = {
                                    'cui': related_cui,
                                    'text': related_name,
                                    'relation_type': relation_type,
                                    'expansion_type': 'hierarchical_expansion',
                                    'source': 'umls_local_relations',
                                    'atom_data': related_atom_data  # 保存原始atom数据用于质量评分
                                }
                                hierarchical_relations.append(hierarchical_item)
                                
                                # 标记为已见过
                                self.deduper.add_seen(related_cui, related_name, 'hierarchical_expansion')
        
        except Exception as e:
            print(f"Error getting hierarchical relations for {cui}: {e}")
        
        # 应用去重过滤，保留质量更高的版本
        return self.deduper.filter_duplicates(hierarchical_relations)
    
    def _get_semantic_relations_db(self, cui: str) -> List[Dict[str, Any]]:
        """Get semantic relations using local database with deduplication and filtering"""
        semantic_relations = []
        
        try:
            relations_response = self.umls_db.get_concept_relations(cui)
            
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
                            
                            # Get name for related concept with filtering
                            related_name, related_atom_data = self._get_concept_name_with_filtering_db(related_cui)
                            if related_name:
                                # 检查是否重复
                                if self.deduper.is_duplicate(related_cui, related_name, 'relational_path_expansion'):
                                    continue
                                    
                                semantic_item = {
                                    'cui': related_cui,
                                    'text': related_name,
                                    'relation_type': rela_type,
                                    'expansion_type': 'relational_path_expansion',
                                    'source': 'umls_local_relations',
                                    'atom_data': related_atom_data  # 保存原始atom数据用于质量评分
                                }
                                semantic_relations.append(semantic_item)
                                
                                # 标记为已见过
                                self.deduper.add_seen(related_cui, related_name, 'relational_path_expansion')
        
        except Exception as e:
            print(f"Error getting semantic relations for {cui}: {e}")
        
        # 应用去重过滤，保留质量更高的版本
        return self.deduper.filter_duplicates(semantic_relations)
    
    def _get_concept_name_with_filtering_db(self, cui: str) -> Tuple[str, dict]:
        """
        Get preferred concept name using local database with SAB/TTY filtering
        
        Returns:
            tuple: (concept_name, atom_data) or ("", {}) if not found or filtered out
        """
        try:
            concept_response = self.umls_db.get_concept_info(cui)
            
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
            print(f"Error getting concept name for {cui}: {e}")
            return "", {}
    
    def _expand_entities_fallback(self, entities: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
        """
        Fallback expansion when database is not available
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
        Process entities and return structured output using local database
        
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
            "expansion_method": "umls_local_db" if self.db_available else "fallback",
            "umls_db_available": self.db_available,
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
    
    parser = argparse.ArgumentParser(description='UMLS Local Database Entity Expander')
    parser.add_argument('--db', type=str, default='/mnt/29T_HardDisk/chengrongfeng_private/dataset/umlsForQE.db', help='Path to UMLS SQLite database')
    parser.add_argument('--cui', type=str, help='CUI to expand (for testing)')
    parser.add_argument('--search', type=str, help='Search term to find concepts')
    
    args = parser.parse_args()
    
    try:
        expander = EntityExpander(db_path=args.db)
        
        if args.cui:
            # Test with single CUI
            test_entities = [{
                "text": "test_entity",
                "label": "TEST",
                "cuis": [{"cui": args.cui, "score": 0.9}]
            }]
            
            result = expander.process_entities(test_entities)
            print("UMLS Local Database Entity Expansion Results:")
            print("=" * 50)
            print(json.dumps(result, indent=2, ensure_ascii=False))
            
        elif args.search:
            # Test search functionality
            print(f"Searching for: {args.search}")
            search_results = expander.umls_db.search_concepts(args.search)
            print("Search Results:")
            print("=" * 50)
            print(json.dumps(search_results, indent=2, ensure_ascii=False))
            
        else:
            # Test database connection
            print("Database connection successful!")
            print("Usage examples:")
            print("  python entity_expand.py --db umls.db --cui C0011849")
            print("  python entity_expand.py --db umls.db --search diabetes")
    
    except Exception as e:
        print(f"Error: {e}")
        print("Make sure the UMLS SQLite database exists at the specified path")


if __name__ == "__main__":
    main()