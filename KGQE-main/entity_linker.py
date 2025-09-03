# Install dependencies
# pip install scispacy
# pip install https://s3-us-west-2.amazonaws.com/ai2-s2-scispacy/releases/v0.5.3/en_ner_bc5cdr_md-0.5.3.tar.gz

# Try to import required dependencies, comment out if not available
try:
    import spacy
    from scispacy.candidate_generation import CandidateGenerator
    from scispacy.linking import EntityLinker as ScispaCyEntityLinker
    from scispacy.candidate_generation import load_approximate_nearest_neighbours_index
    DEPENDENCIES_AVAILABLE = True
except ImportError:
    print("Warning: scispacy dependencies not available. Please install:")
    print("pip install scispacy")
    print("pip install https://s3-us-west-2.amazonaws.com/ai2-s2-scispacy/releases/v0.5.3/en_ner_bc5cdr_md-0.5.3.tar.gz")
    DEPENDENCIES_AVAILABLE = False

from typing import List, Dict, Any
import json
import re

class EntityLinker:
    """
    Medical Entity Linker using scispaCy and UMLS
    Falls back to simple pattern matching if dependencies unavailable
    """
    
    def __init__(self, score_threshold: float = 0.7):
        """
        Initialize Entity Linker with UMLS
        
        Args:
            score_threshold: Minimum confidence score for entity linking
        """
        self.score_threshold = score_threshold
        self.nlp = None
        
        if DEPENDENCIES_AVAILABLE:
            self.nlp = self._load_model()
        else:
            print("Using fallback pattern-based entity extraction")
    
    def _load_model(self):
        """Load the scispaCy model with UMLS entity linker"""
        try:
            nlp = spacy.load("/mnt/29T_HardDisk/chengrongfeng_private/AIQE/KGQE-main/en_core_sci_sm-0.5.1/en_core_sci_sm/en_core_sci_sm-0.5.1")
            
            linker = ScispaCyEntityLinker(resolve_abbreviations=True, name="umls")
            nlp.add_pipe("scispacy_linker", config={"resolve_abbreviations": True, "linker_name": "umls"})
            
            return nlp
        except Exception as e:
            print(f"Error loading model: {e}")
            print("Please ensure you have installed the required packages:")
            print("pip install scispacy")
            print("pip install https://s3-us-west-2.amazonaws.com/ai2-s2-scispacy/releases/v0.5.3/en_ner_bc5cdr_md-0.5.3.tar.gz")
            return None
    
    def _extract_entities_with_spacy(self, query: str) -> List[Dict[str, Any]]:
        """Extract entities using scispaCy and UMLS"""
        if self.nlp is None:
            return []
        
        doc = self.nlp(query)
        entities = []
        
        for ent in doc.ents:
            entity_data = {
                "text": ent.text,
                "label": ent.label_,
                "start_char": ent.start_char,
                "end_char": ent.end_char,
                "cuis": []
            }
            
            # Get UMLS mappings if available with score filtering
            if ent._.kb_ents:
                high_quality_mappings = [(cui, score) for cui, score in ent._.kb_ents if score >= self.score_threshold]
                for cui, score in high_quality_mappings:
                    entity_data["cuis"].append({
                        "cui": cui,
                        "score": score
                    })
            
            if entity_data["cuis"]:  # Only include entities with valid CUI mappings
                entities.append(entity_data)
        
        return entities
    
    def _extract_entities_fallback(self, query: str) -> List[Dict[str, Any]]:
        """
        Fallback entity extraction using pattern matching
        This is a simplified version for when scispaCy is not available
        """
        # Common medical terms patterns
        medical_patterns = {
            "symptoms": r"\b(pain|ache|fever|cough|headache|nausea|vomiting|fatigue|weakness|dizziness)\b",
            "conditions": r"\b(diabetes|hypertension|pneumonia|bronchitis|asthma|arthritis|migraine)\b",
            "body_parts": r"\b(head|chest|abdomen|back|heart|lung|stomach|liver|kidney)\b",
            "medications": r"\b(metformin|insulin|aspirin|ibuprofen|acetaminophen|antibiotics)\b"
        }
        
        entities = []
        entity_id = 1
        
        for category, pattern in medical_patterns.items():
            matches = re.finditer(pattern, query, re.IGNORECASE)
            for match in matches:
                # Generate a pseudo-CUI for fallback mode
                pseudo_cui = f"C{hash(match.group().lower()) % 10000000:07d}"
                
                entities.append({
                    "text": match.group(),
                    "label": category.upper(),
                    "start_char": match.start(),
                    "end_char": match.end(),
                    "cuis": [{
                        "cui": pseudo_cui,
                        "score": 0.8  # Fixed score for pattern matching
                    }]
                })
                entity_id += 1
        
        return entities
    
    def extract_entities(self, query: str) -> List[Dict[str, Any]]:
        """
        Extract entities from input query
        
        Args:
            query: Input query string
            
        Returns:
            List of extracted entities with CUI and confidence scores
        """
        if DEPENDENCIES_AVAILABLE and self.nlp is not None:
            return self._extract_entities_with_spacy(query)
        else:
            return self._extract_entities_fallback(query)
    
    def process_query(self, query: str) -> Dict[str, Any]:
        """
        Process input query and return structured output
        
        Args:
            query: Input query string
            
        Returns:
            Structured output with original query and extracted entities
        """
        entities = self.extract_entities(query)
        
        return {
            "original_query": query,
            "entities": entities,
            "entity_count": len(entities),
            "extraction_method": "scispacy_umls" if (DEPENDENCIES_AVAILABLE and self.nlp is not None) else "pattern_matching"
        }

def main():
    """Main function to run the entity linking pipeline"""
    import sys
    
    if len(sys.argv) < 2:
        print("Usage: python entity_linker.py <query>")
        print("Example: python entity_linker.py \"patient presents with headache and fever\"")
        return
    
    query = sys.argv[1]
    
    linker = EntityLinker(score_threshold=0.7)
    result = linker.process_query(query)
    
    print("Entity Linking Results:")
    print("=" * 50)
    print(json.dumps(result, indent=2, ensure_ascii=False))

if __name__ == "__main__":
    main()