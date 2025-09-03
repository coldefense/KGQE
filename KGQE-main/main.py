#!/usr/bin/env python3
"""
UMLS Local Data-based Medical Query Enhancement Pipeline

This script orchestrates the entire medical query enhancement system using local UMLS data:
1. Entity Linking: Extract medical entities from input query (with UMLS CUIs)
2. Entity Expansion: Expand entities using local UMLS full_data
3. Query Generation: Generate enhanced queries using LLM with UMLS-expanded entities
4. Semantic Evaluation: Evaluate and rank generated queries using LLM to select the best 4

Uses local UMLS full_data files - no API required.

Usage:
    python main.py "patient presents with headache and fever"
    python main.py "patient presents with headache and fever" --umls-data-path /path/to/umls/data
    python main.py "patient presents with headache and fever" --iterative --export results.json
"""

import sys
import json
import argparse
from typing import Dict, Any
import datetime
from tqdm import tqdm

# Import our modules using dynamic loading to handle missing dependencies
import importlib.util

def load_module_from_file(module_name: str, file_path: str):
    """Safely load a module from a file path"""
    spec = importlib.util.spec_from_file_location(module_name, file_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Could not load module {module_name} from {file_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

# Get the current directory for relative imports
import os
current_dir = os.path.dirname(os.path.abspath(__file__))

# Load entity_linker
entity_linker_module = load_module_from_file("entity_linker", os.path.join(current_dir, "entity_linker.py"))
EntityLinker = entity_linker_module.EntityLinker

# Load entity_expand (Local data version)
entity_expand_module = load_module_from_file("entity_expand", os.path.join(current_dir, "entity_expand", "entity_expand.py"))
EntityExpander = entity_expand_module.EntityExpander

# Load query_generation
query_generation_module = load_module_from_file("query_generation", os.path.join(current_dir, "query_generation", "query_generation.py"))
QueryGenerator = query_generation_module.QueryGenerator

# Load semantic_eval
semantic_eval_module = load_module_from_file("semantic_eval", os.path.join(current_dir, "semantic_eval.py"))
SemanticQueryEvaluator = semantic_eval_module.SemanticQueryEvaluator
CandidateQuery = semantic_eval_module.CandidateQuery
ExpansionStrategy = semantic_eval_module.ExpansionStrategy

class UMLSLocalQueryPipeline:
    """
    UMLS Local Data-based Medical Query Enhancement Pipeline
    
    This pipeline uses local UMLS full_data files for all operations,
    providing fast offline processing without API dependencies.
    
    Pipeline steps:
    1. Entity Linking: Extract medical entities from input query (with UMLS CUIs)
    2. Entity Expansion: Expand entities using local UMLS data
    3. Query Generation: Generate enhanced queries using LLM with UMLS-expanded entities
    4. Semantic Evaluation: Evaluate and rank generated queries using LLM
    """
    
    def __init__(self, umls_data_path: str = "/mnt/29T_HardDisk/chengrongfeng_private/dataset/umlsForQE.db", score_threshold: float = 0.7):
        """
        Initialize the UMLS Local Data-based pipeline
        
        Args:
            umls_data_path: Path to UMLS full_data directory (if None, uses default location)
            score_threshold: Minimum confidence score for entity linking
        """
        print("Initializing UMLS Local Data-based Medical Query Enhancement Pipeline...")
        
        # Initialize components
        self.entity_linker = EntityLinker(score_threshold=score_threshold)
        self.umls_data_path= umls_data_path
        self.entity_expander = EntityExpander()
        self.query_generator = QueryGenerator()
        self.semantic_evaluator = SemanticQueryEvaluator()
        
        # Check what methods are available
        # self.data_available = self._check_data_availability()
        
        print(f"Pipeline initialized successfully!")
        # print(f"UMLS Local Data available: {self.data_available}")
    
    # def _check_data_availability(self) -> bool:
    #     """Check if UMLS local data is available"""
    #     # Check if entity expander has data access
    #     if hasattr(self.entity_expander, 'data_available'):
    #         return self.entity_expander.data_available
    #     elif hasattr(self.entity_expander, 'umls_data_available'):
    #         return self.entity_expander.umls_data_available
    #     return False
    
    def process_iterative_query(self, query: str, detailed_output: bool = False) -> Dict[str, Any]:
        """
        Process a medical query through iterative optimization pipeline
        
        Args:
            query: Input medical query (q_0)
            detailed_output: Include detailed intermediate steps
            
        Returns:
            Complete iterative pipeline results with all rounds
        """
        max_iterations = 6  # Fixed maximum iterations
        print(f"\nStarting Iterative Query Optimization: '{query}' (Max: {max_iterations} rounds)")
        print("=" * 80)
        
        iteration_history = []
        previous_avg_score = 0.0
        best_round = 0
        
        for round_num in range(1, max_iterations + 1):
            print(f"\n🔄 ROUND {round_num}")
            print("-" * 50)
            
            # Determine input query for this round
            if round_num == 1:
                current_input = query  # q_0 for first round
                reference_query = ""
            else:
                # Combine q_0 + q_(n-1)_best for subsequent rounds
                previous_best = iteration_history[round_num-2]["best_query"]
                current_input = f"{query} {previous_best}"
                reference_query = previous_best
            
            print(f"Input query: '{current_input}'")
            if reference_query:
                print(f"Reference query: '{reference_query}'")
            
            # Execute pipeline for this round
            try:
                round_result = self._execute_single_round(
                    current_input, query, reference_query, round_num, detailed_output
                )
                
                # Calculate average score for this round
                if round_result["best_4_queries"]:
                    scores = [q.get("relevance_score", 0) for q in round_result["best_4_queries"]]
                    current_avg_score = sum(scores) / len(scores)
                else:
                    current_avg_score = 0.0
                
                # Store round results
                round_info = {
                    "round": round_num,
                    "input_query": current_input,
                    "reference_query": reference_query,
                    "pipeline_result": round_result,
                    "best_query": round_result["best_4_queries"][0]["query"] if round_result["best_4_queries"] else "",
                    "average_score": current_avg_score,
                    "top_4_scores": scores if round_result["best_4_queries"] else []
                }
                iteration_history.append(round_info)
                
                print(f"Round {round_num} average score: {current_avg_score:.2f}")
                
                # Check stopping condition: score decrease
                if round_num > 1 and current_avg_score < previous_avg_score:
                    print(f"🛑 Stopping: Round {round_num} score ({current_avg_score:.2f}) < Round {round_num-1} score ({previous_avg_score:.2f})")
                    best_round = round_num - 1
                    break
                else:
                    best_round = round_num
                    previous_avg_score = current_avg_score
                
                if round_num == max_iterations:
                    print(f"🏁 Reached maximum iterations ({max_iterations})")
                    
            except Exception as e:
                print(f"❌ Error in round {round_num}: {e}")
                if round_num == 1:
                    raise e  # Re-raise if first round fails
                else:
                    # Use previous round as best if current round fails
                    best_round = round_num - 1
                    break
        
        # Compile final results
        final_result = {
            "original_query": query,
            "total_rounds": len(iteration_history),
            "best_round": best_round,
            "iteration_history": iteration_history,
            "final_best_queries": iteration_history[best_round-1]["pipeline_result"]["best_4_queries"] if best_round > 0 else [],
            "optimization_summary": {
                "initial_score": iteration_history[0]["average_score"] if iteration_history else 0,
                "final_score": iteration_history[best_round-1]["average_score"] if best_round > 0 else 0,
                "improvement": (iteration_history[best_round-1]["average_score"] - iteration_history[0]["average_score"]) if best_round > 0 and iteration_history else 0,
                "convergence_round": best_round
            }
        }
        
        print(f"\n✅ Iterative optimization completed!")
        print(f"Best round: {best_round}, Final score: {final_result['optimization_summary']['final_score']:.2f}")
        return final_result
    
    def _execute_single_round(self, input_query: str, original_query: str, reference_query: str, round_num: int, detailed_output: bool) -> Dict[str, Any]:
        """Execute a single round of the pipeline"""
        
        # Step 1: Entity Linking
        print("Step 1: UMLS Entity Linking...")
        entity_linking_result = self.entity_linker.process_query(input_query)
        entities = entity_linking_result["entities"]
        
        print(f"  - Found {len(entities)} entities")
        if detailed_output and entities:
            for i, entity in enumerate(entities[:3], 1):
                print(f"    {i}. {entity['text']} (CUI: {entity['cuis'][0]['cui'] if entity['cuis'] else 'N/A'})")
        
        # Step 2: Entity Expansion
        print("Step 2: UMLS Local Data Entity Expansion...")
        entity_expansion_result = self.entity_expander.process_entities(entities)
        
        # Handle expansion result format
        if 'original_query_concepts' in entity_expansion_result:
            all_expanded = []
            for category in ['original_query_concepts', 'synonym_expansion', 'hierarchical_expansion', 'relational_path_expansion']:
                all_expanded.extend(entity_expansion_result.get(category, []))
            expanded_entities = all_expanded
        else:
            expanded_entities = entity_expansion_result.get("expanded_entities", [])
        
        print(f"  - Expanded to {len(expanded_entities)} entities")
        
        # Step 3: Query Generation (with reference query)
        print("Step 3: LLM-based Query Generation...")
        query_generation_result = self.query_generator.process_query_generation(
            original_query, expanded_entities, reference_query
        )
        generated_queries = query_generation_result["generated_queries"]
        
        print(f"  - Generated {len(generated_queries)} queries")
        if detailed_output:
            for i, gen_query in enumerate(generated_queries, 1):
                print(f"    {i}. [{gen_query['strategy']}] {gen_query['query']}")
        
        # Step 4: Semantic Evaluation
        print("Step 4: LLM-based Semantic Evaluation...")
        candidate_queries = []
        for gen_query in generated_queries:
            strategy_map = {
                # "original query": ExpansionStrategy.SYNONYM_REPLACEMENT,
                "synonym replacement": ExpansionStrategy.SYNONYM_REPLACEMENT,
                "term addition": ExpansionStrategy.TERM_ADDITION,
                "combination generation": ExpansionStrategy.COMBINATION_GENERATION
            }
            if gen_query["strategy"] == "reference query":
                continue
            strategy = gen_query.get('strategy', '')

            candidate_query = CandidateQuery(
                query_text=gen_query['query'],
                strategy=strategy,
                source_concepts=[],
                confidence_score=0.0,
                relevance_score=0.0
            )
            candidate_queries.append(candidate_query)
        
        evaluation_results, best_4_queries = self.semantic_evaluator.evaluate_candidates(
            original_query, candidate_queries
        )
        
        print(f"  - Evaluated {len(evaluation_results)} queries, selected top 4")
        
        # Convert to dict format
        best_queries_dict = []
        for query_obj in best_4_queries:
            best_queries_dict.append({
                "query": query_obj.query_text,
                "strategy": query_obj.strategy,
                "relevance_score": query_obj.relevance_score
            })
        
        return {
            "entity_linking": entity_linking_result,
            "entity_expansion": entity_expansion_result, 
            "query_generation": query_generation_result,
            "semantic_evaluation": {
                "evaluation_results": [
                    {
                        "query": result.query.query_text,
                        "strategy": result.query.strategy,
                        "relevance_score": result.relevance_score,
                        "semantic_similarity": result.semantic_similarity,
                        "concept_coverage": result.concept_coverage,
                        "query_specificity": result.query_specificity,
                        "reasoning": result.reasoning
                    } for result in evaluation_results
                ],
                "total_evaluated": len(evaluation_results)
            },
            "best_4_queries": best_queries_dict
        }
    
    def process_query(self, query: str, detailed_output: bool = False) -> Dict[str, Any]:
        """
        Process a medical query through the entire UMLS-based pipeline
        
        Args:
            query: Input medical query (q_0)
            detailed_output: Include detailed intermediate steps
            
        Returns:
            Complete pipeline results including all intermediate steps
        """
        print(f"\nProcessing query: '{query}'")
        print("=" * 80)
        
        # Step 1: Entity Linking with UMLS (q_0 -> e_0)
        print("Step 1: UMLS Entity Linking...")
        entity_linking_result = self.entity_linker.process_query(query)
        entities = entity_linking_result["entities"]
        extraction_method = entity_linking_result.get("extraction_method", "unknown")
        
        print(f"  - Found {len(entities)} entities")
        print(f"  - Extraction method: {extraction_method}")
        
        if detailed_output:
            for i, entity in enumerate(entities[:3], 1):  # Show first 3
                print(f"    {i}. {entity['text']} (CUI: {entity['cuis'][0]['cui'] if entity['cuis'] else 'N/A'})")
        
        # Step 2: UMLS Local Data Entity Expansion (e_0 -> ee_0)
        print("\nStep 2: UMLS Local Data Entity Expansion...")
        entity_expansion_result = self.entity_expander.process_entities(entities)
        
        # Handle both new format and old format for backward compatibility
        if 'original_query_concepts' in entity_expansion_result:
            # New format with categorized results
            all_expanded = []
            for category in ['original_query_concepts', 'synonym_expansion', 'hierarchical_expansion', 'relational_path_expansion']:
                all_expanded.extend(entity_expansion_result.get(category, []))
            expanded_entities = all_expanded
            expansion_method = entity_expansion_result.get("expansion_method", "unknown")
            data_available = entity_expansion_result.get("umls_data_available", False)
        else:
            # Old format fallback
            expanded_entities = entity_expansion_result.get("expanded_entities", [])
            expansion_method = entity_expansion_result.get("expansion_method", "unknown")
            data_available = entity_expansion_result.get("umls_data_available", False)
        
        print(f"  - Expanded to {len(expanded_entities)} entities")
        print(f"  - Expansion method: {expansion_method}")
        print(f"  - UMLS Local Data available: {data_available}")
        
        if detailed_output:
            # Show expansion breakdown for new format
            if 'original_query_concepts' in entity_expansion_result:
                stats = entity_expansion_result.get('expansion_statistics', {})
                print(f"    - Original concepts: {stats.get('original_count', 0)}")
                print(f"    - Synonyms: {stats.get('synonym_count', 0)}")
                print(f"    - Hierarchical relations: {stats.get('hierarchical_count', 0)}")
                print(f"    - Semantic relations: {stats.get('relational_path_count', 0)}")
            else:
                # Fallback analysis for old format
                synonym_count = len([e for e in expanded_entities if e.get('relation_type') == 'synonym'])
                hierarchical_count = len([e for e in expanded_entities if e.get('expansion_type') == 'hierarchical'])
                semantic_count = len([e for e in expanded_entities if e.get('expansion_type') == 'semantic'])
                
                print(f"    - Synonyms: {synonym_count}")
                print(f"    - Hierarchical relations: {hierarchical_count}")
                print(f"    - Semantic relations: {semantic_count}")
        
        # Step 3: LLM Query Generation (q_0 + ee_0 -> q_1)
        print("\nStep 3: LLM-based Query Generation...")
        query_generation_result = self.query_generator.process_query_generation(query, expanded_entities)
        generated_queries = query_generation_result["generated_queries"]
        umls_coverage = query_generation_result.get("umls_coverage", 0)
        
        print(f"  - Generated {len(generated_queries)} queries")
        print(f"  - UMLS coverage: {umls_coverage:.2%}")
        
        if detailed_output:
            for i, gen_query in enumerate(generated_queries, 1):
                print(f"    {i}. [{gen_query['strategy']}] {gen_query['query']}")
        
        # Step 4: Semantic Evaluation (q_1 -> q_best)
        print("\nStep 4: LLM-based Semantic Evaluation...")
        
        # Convert generated queries to CandidateQuery objects
        candidate_queries = []
        for gen_query in generated_queries:
            strategy_map = {
                "original query": ExpansionStrategy.SYNONYM_REPLACEMENT,
                "synonym replacement": ExpansionStrategy.SYNONYM_REPLACEMENT,
                "term addition": ExpansionStrategy.TERM_ADDITION,
                "combination generation": ExpansionStrategy.COMBINATION_GENERATION,
                "reference query": ExpansionStrategy.SYNONYM_REPLACEMENT,
                "reference-based synonym replacement v1": ExpansionStrategy.SYNONYM_REPLACEMENT,
                "reference-based synonym replacement v2": ExpansionStrategy.SYNONYM_REPLACEMENT,
                "reference-guided term addition v1": ExpansionStrategy.TERM_ADDITION,
                "reference-guided term addition v2": ExpansionStrategy.TERM_ADDITION,
                "reference-evolved combination v1": ExpansionStrategy.COMBINATION_GENERATION,
                "reference-evolved combination v2": ExpansionStrategy.COMBINATION_GENERATION,
                "reference-evolved combination v3": ExpansionStrategy.COMBINATION_GENERATION
            }

            print(f"  {gen_query}___{gen_query.get('strategy', '')}")
            strategy = strategy_map.get(gen_query.get('strategy', ''), ExpansionStrategy.COMBINATION_GENERATION)
            
            candidate_query = CandidateQuery(
                query_text=gen_query['query'],
                strategy=strategy,
                source_concepts=[],  # Will be populated if needed
                confidence_score=0.0,
                relevance_score=0.0
            )
            candidate_queries.append(candidate_query)
        
        # Perform semantic evaluation
        evaluation_results, best_4_queries = self.semantic_evaluator.evaluate_candidates(
            query, candidate_queries
        )
        
        print(f"  - Evaluated {len(evaluation_results)} candidate queries")
        print(f"  - Selected top 4 best queries")
        
        if detailed_output:
            for i, result in enumerate(evaluation_results[:4], 1):
                print(f"    {i}. Score: {result.relevance_score:.1f} - {result.query.query_text}")
        
        # Convert best queries back to dict format for consistency
        best_queries_dict = []
        for query_obj in best_4_queries:
            best_queries_dict.append({
                "query": query_obj.query_text,
                "strategy": query_obj.strategy,
                "relevance_score": query_obj.relevance_score
            })
        
        # Combine all results
        pipeline_result = {
            "input_query": query,
            "pipeline_info": {
                "umls_data_available": data_available,
                "extraction_method": extraction_method,
                "expansion_method": expansion_method,
                "umls_coverage": umls_coverage,
                "timestamp": datetime.datetime.now().isoformat()
            },
            "step1_entity_linking": entity_linking_result,
            "step2_entity_expansion": entity_expansion_result,
            "step3_query_generation": query_generation_result,
            "step4_semantic_evaluation": {
                "evaluation_results": [
                    {
                        "query": result.query.query_text,
                        "strategy": result.query.strategy,
                        "relevance_score": result.relevance_score,
                        "semantic_similarity": result.semantic_similarity,
                        "concept_coverage": result.concept_coverage,
                        "query_specificity": result.query_specificity,
                        "reasoning": result.reasoning
                    } for result in evaluation_results
                ],
                "best_4_queries": best_queries_dict,
                "total_evaluated": len(evaluation_results)
            },
            "final_queries": best_queries_dict,  # Updated to use evaluated best queries
            "summary": {
                "original_query": query,
                "entities_found": len(entities),
                "entities_expanded": len(expanded_entities),
                "queries_generated": len(generated_queries),
                "queries_evaluated": len(evaluation_results),
                "best_queries_selected": len(best_4_queries),
                "umls_entities": query_generation_result.get("umls_entities_count", 0),
                "fallback_entities": query_generation_result.get("fallback_entities_count", 0)
            }
        }
        
        print(f"\n✓ Pipeline processing completed successfully!")
        return pipeline_result
    
    def print_results(self, result: Dict[str, Any], show_details: bool = False):
        """
        Print pipeline results in a formatted way
        
        Args:
            result: Pipeline result dictionary
            show_details: Show detailed information
        """
        print("\n" + "=" * 80)
        print("UMLS LOCAL DATA-based MEDICAL QUERY ENHANCEMENT RESULTS")
        print("=" * 80)
        
        # Check if this is iterative or single-pass result
        if 'iteration_history' in result:
            # This is an iterative result
            self._print_iterative_results(result, show_details)
        else:
            # This is a single-pass result
            self._print_single_results(result, show_details)
        
        print("\n" + "=" * 80)
    
    def _print_iterative_results(self, result: Dict[str, Any], show_details: bool = False):
        """Print iterative optimization results"""
        
        # Optimization summary
        print(f"\nIterative Optimization Summary:")
        print(f"  ├─ Original Query: {result['original_query']}")
        print(f"  ├─ Total Rounds: {result['total_rounds']}")
        print(f"  ├─ Best Round: {result['best_round']}")
        print(f"  ├─ Initial Score: {result['optimization_summary']['initial_score']:.2f}")
        print(f"  ├─ Final Score: {result['optimization_summary']['final_score']:.2f}")
        print(f"  └─ Improvement: {result['optimization_summary']['improvement']:+.2f}")
        
        # Final best queries
        print(f"\nFinal Best Queries (Round {result['best_round']}):")
        for i, query in enumerate(result['final_best_queries'], 1):
            strategy = query.get('strategy', 'unknown')
            score = query.get('relevance_score', 0)
            print(f"  {i}. [Score: {score:.1f}] [{strategy}] {query['query']}")
        
        # Round-by-round details if requested
        if show_details:
            print(f"\nRound-by-Round Details:")
            for round_info in result['iteration_history']:
                round_num = round_info['round']
                avg_score = round_info['average_score']
                print(f"\n  🔄 Round {round_num} (Avg Score: {avg_score:.2f}):")
                print(f"     Input: {round_info['input_query']}")
                if round_info['reference_query']:
                    print(f"     Reference: {round_info['reference_query']}")
                
                best_queries = round_info['pipeline_result']['best_4_queries']
                for i, query in enumerate(best_queries, 1):
                    score = query.get('relevance_score', 0)
                    print(f"     {i}. [Score: {score:.1f}] {query['query']}")
    
    def _print_single_results(self, result: Dict[str, Any], show_details: bool = False):
        """Print single-pass pipeline results"""
        
        # Pipeline info
        pipeline_info = result.get('pipeline_info', {})
        print(f"\nPipeline Information:")
        print(f"  ├─ UMLS Local Data Available: {pipeline_info.get('umls_data_available', False)}")
        print(f"  ├─ Entity Extraction: {pipeline_info.get('extraction_method', 'unknown')}")
        print(f"  ├─ Entity Expansion: {pipeline_info.get('expansion_method', 'unknown')}")
        print(f"  └─ UMLS Coverage: {pipeline_info.get('umls_coverage', 0):.2%}")
        
        # Query info
        print(f"\nQuery Processing:")
        print(f"  ├─ Original Query: {result['input_query']}")
        print(f"  ├─ Entities Found: {result['summary']['entities_found']}")
        print(f"  ├─ Entities Expanded: {result['summary']['entities_expanded']}")
        print(f"  ├─ Queries Generated: {result['summary']['queries_generated']}")
        print(f"  ├─ Queries Evaluated: {result['summary']['queries_evaluated']}")
        print(f"  └─ Best Queries Selected: {result['summary']['best_queries_selected']}")
        
        # Final best queries (after semantic evaluation)
        print(f"\nFinal Best Queries (After Semantic Evaluation):")
        for i, query in enumerate(result['final_queries'], 1):
            strategy = query.get('strategy', 'unknown')
            score = query.get('relevance_score', 0)
            print(f"  {i}. [Score: {score:.1f}] [{strategy}] {query['query']}")
        
        # Show all generated queries if detailed
        if show_details and 'step3_query_generation' in result:
            generated_queries = result['step3_query_generation'].get('generated_queries', [])
            if generated_queries:
                print(f"\nAll Generated Queries (Before Evaluation):")
                for i, query in enumerate(generated_queries, 1):
                    strategy = query.get('strategy', 'unknown')
                    print(f"  {i}. [{strategy}] {query['query']}")
        
        # Semantic evaluation details
        if show_details and 'step4_semantic_evaluation' in result:
            eval_results = result['step4_semantic_evaluation'].get('evaluation_results', [])
            if eval_results:
                print(f"\nSemantic Evaluation Details:")
                for i, eval_result in enumerate(eval_results, 1):
                    print(f"  {i}. Query: {eval_result['query']}")
                    print(f"     ├─ Relevance Score: {eval_result['relevance_score']:.1f}")
                    print(f"     ├─ Semantic Similarity: {eval_result['semantic_similarity']:.1f}")
                    print(f"     ├─ Concept Coverage: {eval_result['concept_coverage']:.1f}")
                    print(f"     ├─ Query Specificity: {eval_result['query_specificity']:.1f}")
                    print(f"     └─ Reasoning: {eval_result['reasoning']}")
                    if i < len(eval_results):
                        print(f"     ")
        
        # Entity analysis (if available)
        if show_details and 'entity_analysis' in result.get('step3_query_generation', {}):
            entity_analysis = result['step3_query_generation']['entity_analysis']
            print(f"\nEntity Analysis:")
            for category, items in entity_analysis.items():
                if items:
                    print(f"  ├─ {category.title()}: {', '.join(items[:3])}")
                    if len(items) > 3:
                        print(f"  │   └─ ... and {len(items)-3} more")
    
    def export_results(self, result: Dict[str, Any], filename: str = ""):
        """
        Export pipeline results to JSON file
        
        Args:
            result: Pipeline result dictionary
            filename: Output filename (will generate if empty)
        """
        if not filename:
            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"umls_local_pipeline_results_{timestamp}.json"
        
        # Convert any remaining non-serializable objects to dict
        serializable_result = self._make_json_serializable(result)
        
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(serializable_result, f, indent=2, ensure_ascii=False)
        
        print(f"\n📄 Results exported to: {filename}")
        return filename
    
    def _make_json_serializable(self, obj):
        """Convert objects to JSON-serializable format"""
        if hasattr(obj, '__dict__'):
            # Convert objects with __dict__ to dictionary
            return {key: self._make_json_serializable(value) for key, value in obj.__dict__.items()}
        elif isinstance(obj, dict):
            return {key: self._make_json_serializable(value) for key, value in obj.items()}
        elif isinstance(obj, list):
            return [self._make_json_serializable(item) for item in obj]
        elif hasattr(obj, 'value'):
            # Handle Enum objects
            return obj.value
        elif hasattr(obj, '__class__') and obj.__class__.__name__ in ['EvaluationResult', 'CandidateQuery', 'ExpansionStrategy']:
            # Handle our custom objects
            if hasattr(obj, 'query'):
                # EvaluationResult
                return {
                    "query": obj.query.query_text if hasattr(obj.query, 'query_text') else str(obj.query),
                    "strategy": obj.query.strategy if hasattr(obj.query, 'strategy') else "unknown",
                    "relevance_score": obj.relevance_score,
                    "semantic_similarity": obj.semantic_similarity,
                    "concept_coverage": obj.concept_coverage,
                    "query_specificity": obj.query_specificity,
                    "reasoning": obj.reasoning
                }
            elif hasattr(obj, 'query_text'):
                # CandidateQuery
                return {
                    "query_text": obj.query_text,
                    "strategy": obj.strategy if hasattr(obj.strategy, 'value') else str(obj.strategy),
                    "source_concepts": obj.source_concepts,
                    "confidence_score": obj.confidence_score,
                    "relevance_score": obj.relevance_score
                }
            else:
                return str(obj)
        else:
            return obj

def process_medical_query(
    query: str,
    iterative: bool = False,
    detailed: bool = False,
    export_path: str = None,
    quiet: bool = False,
    score_threshold: float = 0.7,
    pipeline: UMLSLocalQueryPipeline = None
):
    try:
        # Process query (iterative or single-pass)
        if iterative:
            result = pipeline.process_iterative_query(
                query=query, 
                detailed_output=detailed
            )
        else:
            result = pipeline.process_query(query, detailed_output=detailed)
        
        # Print results (unless quiet mode)
        if not quiet:
            pipeline.print_results(result, show_details=detailed)
        
        # Export results if requested
        if export_path:
            pipeline.export_results(result, export_path)
            if not quiet:
                print(f"✅ Results exported to {export_path}")
        
        return result
        
    except Exception as e:
        print(f"❌ Error: {e}")
        if detailed:
            import traceback
            traceback.print_exc()
        raise
    
def test():
    """
    读取json数据集，用bm25进行检索，存储为KGQE_bm25_results_1.json
    """
    # 方式1：直接调用test函数（实现你要求的效果）
    # result = test()

    # 方式3：简单查询
    # result = process_medical_query("diabetes treatment")

    # 方式4：静默模式，只获取结果不打印
    # result = process_medical_query(
    #     "headache symptoms",
    #     quiet=True
    # )
    # 方式2：自定义参数调用
    pipeline = UMLSLocalQueryPipeline(     # 初始化pipeline，加载模型
        score_threshold=0.7
    )
    result = process_medical_query(
        query="acute chest pain diagnosis",
        iterative=True,
        detailed=True,
        export_path="results.json",
        pipeline=pipeline
    )
    
def main():
    test_path = "/mnt/29T_HardDisk/chengrongfeng_private/AIQE/BioASQ_data/Task12BGoldenEnriched/12B4_golden.json"

    with open(test_path, "r", encoding="utf-8") as f:
        test_data = json.load(f)["questions"]

    pipeline = UMLSLocalQueryPipeline(     # 初始化pipeline，加载模型
        score_threshold=0.7
    )
    all_queries = []
    for item in tqdm(test_data, desc="Processing queries"):
        query_text = item["body"]
        query_id = item["id"]
        result = process_medical_query(
            query=query_text,
            iterative=True,
            detailed=False,
            export_path="results.json",
            pipeline=pipeline
        )
        all_queries.append(
            {
                "query_id": query_id,
                "original_query": query_text,
                "expanded_queries": result["final_best_queries"]
            }
        )
    
    with open("test_expanded_queries/all_queries_4.json", "w", encoding="utf-8") as f:
        json.dump(all_queries, f, ensure_ascii=False, indent=4)

if __name__=="__main__":
    main()