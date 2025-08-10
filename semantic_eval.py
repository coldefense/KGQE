import json
from typing import List, Dict, Tuple, Any
from dataclasses import dataclass
from enum import Enum
import LLM_CALL

class ExpansionStrategy(Enum):
    """查询扩展策略枚举"""
    SYNONYM_REPLACEMENT = "synonym_replacement"
    TERM_ADDITION = "term_addition"
    COMBINATION_GENERATION = "combination_generation"

@dataclass
class CandidateQuery:
    """候选查询结构"""
    query_text: str
    strategy: ExpansionStrategy
    source_concepts: List[str]  # 来源概念
    confidence_score: float = 0.0
    relevance_score: float = 0.0

@dataclass
class EvaluationResult:
    """评估结果结构"""
    query: CandidateQuery
    relevance_score: float
    reasoning: str
    semantic_similarity: float
    concept_coverage: float
    query_specificity: float

class SemanticQueryEvaluator:
    """基于LLM的查询语义评估器"""
    def generate_evaluation_prompt(self, original_query: str, candidate_queries: List[CandidateQuery]) -> str:
        """
        生成用于LLM评估的提示词
        Args:
            original_query: 原始用户查询 q-1
            candidate_queries: 候选查询列表
        Returns:
            格式化的提示词
        """
        
        # 构建候选查询信息
        candidate_info = []
        for i, cand in enumerate(candidate_queries):
            candidate_info.append(f"""
            Candidate Query {i+1}:
            - Query Text: "{cand.query_text}"
            - Expansion Strategy: {cand.strategy.value}
            - Source Concepts: {', '.join(cand.source_concepts)}
            """)
                    
        prompt = f"""
            You are a professional information retrieval and semantic analysis expert. Please evaluate the helpfulness of candidate queries for answering the original query based on knowledge graph semantic information.

            ## Evaluation Dimensions
            Please score each candidate query on the following three dimensions (1-10 points):

            1. **Semantic Similarity**:
            - The degree of semantic similarity between the candidate query and the original query
            - Consider synonyms, hypernym-hyponym relationships, and semantic relevance

            2. **Concept Coverage**:
            - Whether the candidate query covers the core concepts of the original query
            - Whether it introduces valuable related concepts to enhance query expression

            3. **Query Specificity**:
            - The specificity and precision of the candidate query
            - Avoid queries that are too broad or too narrow

            ## Few-Shot Examples

            ### Example 1: Heart Disease Treatment
            **Original Query**: "heart disease treatment methods"

            **Candidate Queries**:
            1. "coronary heart disease interventional therapy" (synonym_replacement)
            2. "acute myocardial infarction thrombolytic therapy indications and contraindications" (term_addition)  
            3. "cardiovascular disease medication therapy versus surgical therapy selection criteria" (combination_generation)

            **Evaluation Results**:
            ```json
            {{
            "evaluations": [
                {{
                "candidate_id": 1,
                "semantic_similarity": 8.2,
                "concept_coverage": 7.5,
                "query_specificity": 8.8,
                "overall_relevance": 8.2,
                "reasoning": "High semantic similarity as coronary heart disease is a major type of heart disease, and interventional therapy is an important treatment method. Good concept coverage but relatively narrow scope. Very high specificity with strong targeting."
                }},
                {{
                "candidate_id": 2,
                "semantic_similarity": 7.8,
                "concept_coverage": 8.5,
                "query_specificity": 9.2,
                "overall_relevance": 8.5,
                "reasoning": "Good semantic relevance as acute myocardial infarction belongs to heart disease category. High concept coverage with added clinical key information like indications and contraindications. Very high specificity with strong clinical practicality."
                }},
                {{
                "candidate_id": 3,
                "semantic_similarity": 9.1,
                "concept_coverage": 9.0,
                "query_specificity": 7.5,
                "overall_relevance": 8.5,
                "reasoning": "Very high semantic similarity as cardiovascular disease encompasses heart disease. Very good concept coverage including both medication and surgical treatment categories. Medium specificity with broad coverage but slightly weak targeting."
                }}
            ],
            "top_4_candidates": [2, 3, 1, 4]
            }}
            ```

            ### Example 2: Hypertension Diagnosis
            **Original Query**: "hypertension diagnostic criteria"

            **Candidate Queries**:
            1. "primary hypertension blood pressure measurement" (synonym_replacement)
            2. "hypertension grading diagnostic criteria and target organ damage assessment" (term_addition)
            3. "adult hypertension screening diagnostic process comprehensive application of blood pressure monitoring and laboratory tests" (combination_generation)

            **Evaluation Results**:
            ```json
            {{
            "evaluations": [
                {{
                "candidate_id": 1,
                "semantic_similarity": 7.5,
                "concept_coverage": 6.8,
                "query_specificity": 7.2,
                "overall_relevance": 7.2,
                "reasoning": "Semantically related but limited coverage. Primary hypertension is the main type, but blood pressure measurement is only part of diagnosis, lacking specific criteria. Medium specificity."
                }},
                {{
                "candidate_id": 2,
                "semantic_similarity": 9.2,
                "concept_coverage": 9.5,
                "query_specificity": 8.8,
                "overall_relevance": 9.2,
                "reasoning": "Highly semantically relevant, fully corresponding to original query intent. Comprehensive concept coverage including grading criteria and target organ damage as important diagnostic elements. High specificity with strong clinical guidance value."
                }},
                {{
                "candidate_id": 3,
                "semantic_similarity": 8.0,
                "concept_coverage": 8.2,
                "query_specificity": 6.5,
                "overall_relevance": 7.6,
                "reasoning": "Good semantic relevance covering diagnostic process. Relatively comprehensive concept coverage but complex expression. Low specificity, too broad, may affect retrieval precision."
                }}
            ],
            "top_4_candidates": [2, 3, 1, 4]
            }}
            ```
            ## Now Please Evaluate Current Query

            **Original User Query**: "{original_query}"

            **Candidate Query List**:
            {''.join(candidate_info)}

            ## Output Requirements
            Please strictly follow the JSON format of the above examples for output evaluation results, ensuring:
            - Semantic similarity scoring considers hierarchical relationships of medical concepts
            - Concept coverage evaluates whether core medical elements are included
            - Query specificity balances precision and practicality
            - Overall relevance is a comprehensive judgment of the three dimensions
            - Reasoning should specifically explain the scoring basis

            Please begin evaluation:    
        """                 ### 我们做成few shot会不会更好？
        return prompt
    
    def parse_llm_response(self, llm_response: str) -> Dict[str, Any]:
        """
        解析LLM返回的评估结果
        Args:
            llm_response: LLM的响应文本
        Returns:
            解析后的评估结果字典
        """
        try:
            # 提取JSON部分
            start_idx = llm_response.find('{')
            end_idx = llm_response.rfind('}') + 1
            json_str = llm_response[start_idx:end_idx]
            
            evaluation_data = json.loads(json_str)
            return evaluation_data
        except (json.JSONDecodeError, ValueError) as e:
            print(f"解析LLM响应失败: {e}")
            return None
    
    def evaluate_candidates(
        self, 
        original_query: str, 
        candidate_queries: List[CandidateQuery]
    ) -> Tuple[List[EvaluationResult], List[CandidateQuery]]:
        """
        评估候选查询并选出最佳的3个
        Args:
            original_query: 原始查询 q-1
            candidate_queries: 候选查询集合 Q_0
        Returns:
            评估结果列表和最佳的3个候选查询
        """
        
        # 生成评估提示词
        prompt = self.generate_evaluation_prompt(original_query, candidate_queries)
        
        # 调用LLM进行评估
        
        llm_response = LLM_CALL.chat(prompt)
        
        # 解析评估结果
        evaluation_data = self.parse_llm_response(llm_response)
        
        if not evaluation_data:
            return [], []
        
        # 构建评估结果对象
        evaluation_results = []
        for eval_item in evaluation_data.get('evaluations', []):
            candidate_id = eval_item['candidate_id'] - 1  # 转换为0索引
            if 0 <= candidate_id < len(candidate_queries):
                result = EvaluationResult(
                    query=candidate_queries[candidate_id],
                    relevance_score=eval_item['overall_relevance'],
                    reasoning=eval_item['reasoning'],
                    semantic_similarity=eval_item['semantic_similarity'],
                    concept_coverage=eval_item['concept_coverage'],
                    query_specificity=eval_item['query_specificity']
                )
                # 更新候选查询的相关性评分
                candidate_queries[candidate_id].relevance_score = eval_item['overall_relevance']
                evaluation_results.append(result)
        
        # 选出最佳的4个候选查询
        top_4_ids = evaluation_data.get('top_4_candidates', [])
        best_4_queries = []
        for query_id in top_4_ids[:4]:  # 确保最多4个
            candidate_id = query_id - 1  # 转换为0索引
            if 0 <= candidate_id < len(candidate_queries):
                best_4_queries.append(candidate_queries[candidate_id])
        
        return evaluation_results, best_4_queries
    
    def _mock_llm_response(self, num_candidates: int) -> str:
        """模拟LLM响应用于测试"""
        evaluations = []
        for i in range(num_candidates):
            evaluations.append({
                "candidate_id": i + 1,
                "semantic_similarity": 7.0 + i * 0.5,
                "concept_coverage": 6.5 + i * 0.3,
                "query_specificity": 7.2 + i * 0.2,
                "overall_relevance": 6.9 + i * 0.3,
                "reasoning": f"Candidate query {i+1} performs well in semantic similarity, concept coverage and other aspects."
            })
        
        mock_response = {
            "evaluations": evaluations,
            "top_4_candidates": [1, 2, 3, 4],
            "summary": "Selected the four candidate queries that perform best across different dimensions."
        }
        
        return json.dumps(mock_response, ensure_ascii=False, indent=2)

# 使用示例
def example_usage():
    """使用示例"""
    
    # 创建评估器
    evaluator = SemanticQueryEvaluator()
    
    
    original_query = "diabetes treatment methods"
    candidate_queries = [
        CandidateQuery(
            query_text="diabetes patient blood glucose management",
            strategy=ExpansionStrategy.SYNONYM_REPLACEMENT,
            source_concepts=["diabetes", "blood glucose control", "blood glucose monitoring"]
        ),
        CandidateQuery(
            query_text="type 2 diabetes patient insulin therapy regimen and dietary control considerations",
            strategy=ExpansionStrategy.TERM_ADDITION,
            source_concepts=["type 2 diabetes", "insulin therapy", "dietary control", "blood glucose monitoring"]
        ),
        CandidateQuery(
            query_text="adult diabetes patient comprehensive treatment synergistic effects of drug therapy and lifestyle intervention",
            strategy=ExpansionStrategy.COMBINATION_GENERATION,
            source_concepts=["adult diabetes", "drug therapy", "lifestyle intervention", "blood glucose management", "complication prevention"]
        ),
        CandidateQuery(
            query_text="hypertension with diabetes treatment",
            strategy=ExpansionStrategy.SYNONYM_REPLACEMENT,
            source_concepts=["hypertension", "diabetes", "comorbidity"]
        ),
        CandidateQuery(
            query_text="diabetic nephropathy early diagnostic biomarkers and preventive measures",
            strategy=ExpansionStrategy.TERM_ADDITION,
            source_concepts=["diabetic nephropathy", "early diagnosis", "biomarkers", "prevention"]
        )
    ]
    
    # 进行评估
    evaluation_results, best_4_queries = evaluator.evaluate_candidates(
        original_query, candidate_queries
    )
    
    # 输出结果
    print("=== 评估结果 ===")
    for result in evaluation_results:
        print(f"查询: {result.query.query_text}")
        print(f"策略: {result.query.strategy.value}")
        print(f"相关性评分: {result.relevance_score}")
        print(f"评估理由: {result.reasoning}")
        print("-" * 50)
    
    print("\n=== 最佳4个候选查询 ===")
    for i, query in enumerate(best_4_queries, 1):
        print(f"{i}. {query.query_text} (策略: {query.strategy.value})")

if __name__ == "__main__":
    example_usage()