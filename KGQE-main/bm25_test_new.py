import os
os.environ["JAVA_HOME"] = "/mnt/29T_HardDisk/chengrongfeng_private/openlogic-openjdk-21.0.5+11-linux-x64"
import numpy as np
from collections import defaultdict
import json
from tqdm import tqdm
from pyserini.search.lucene import LuceneSearcher
import math
from sentence_transformers import SentenceTransformer
import faiss
import os
import glob

class RetrievalWithFaissReranking:
    def __init__(self, index_dir, faiss_index_dir, model_path, device="cuda"):
        """
        初始化检索和重排序系统
        
        Args:
            index_dir: Lucene BM25索引目录
            faiss_index_dir: FAISS索引目录
            model_path: SentenceTransformer模型路径
            device: 设备类型
        """
        # 初始化BM25检索器
        self.searcher = LuceneSearcher(index_dir)
        self.searcher.set_bm25(k1=1.5, b=0.75)
        
        # 初始化语义模型
        print(f"Loading semantic model from: {model_path}")
        self.semantic_model = SentenceTransformer(model_path)
        if device == "cuda":
            import torch
            if torch.cuda.is_available():
                self.semantic_model = self.semantic_model.to(device)
        
        # 加载FAISS索引和ID映射
        print("Loading FAISS index...")
        self.faiss_index = None
        self.id_mapping = []
        self.pmid_to_batch_idx = {}  # PMID到索引位置的映射
        
        self._load_faiss_indices(faiss_index_dir)
        
    def _load_faiss_indices(self, faiss_index_dir):
        """加载合并后的FAISS索引和ID映射"""
        # 合并后的索引文件路径
        index_file = os.path.join(faiss_index_dir, "pubmed_index_merged.faiss")
        id_file = os.path.join(faiss_index_dir, "id_mapping_merged.json")
        
        print(f"Loading merged FAISS index from: {index_file}")
        print(f"Loading ID mapping from: {id_file}")
        
        # 检查文件是否存在
        if not os.path.exists(index_file):
            raise FileNotFoundError(f"FAISS index file not found: {index_file}")
        if not os.path.exists(id_file):
            raise FileNotFoundError(f"ID mapping file not found: {id_file}")
        
        # 加载FAISS索引
        self.faiss_index = faiss.read_index(index_file)
        print(f"FAISS index loaded: {self.faiss_index.ntotal} vectors, dimension: {self.faiss_index.d}")
        
        # 加载ID映射
        with open(id_file, 'r', encoding='utf-8') as f:
            self.id_mapping = json.load(f)
        
        print(f"ID mapping loaded: {len(self.id_mapping)} documents")
        
        # 建立PMID到索引位置的映射
        for idx, pmid in enumerate(self.id_mapping):
            self.pmid_to_batch_idx[str(pmid)] = idx
        
        print(f"✅ Successfully loaded merged FAISS index with {len(self.id_mapping)} documents")
    
    def search_with_scores(self, query, k=100):
        """执行BM25检索"""
        hits = self.searcher.search(query, k=k)
        return [(hit.docid, hit.score, rank+1) for rank, hit in enumerate(hits)]
    
    def rrf_fusion(self, original_results, expanded_results_list, expanded_queries_info, 
                   k=60, strategy_weights=None):
        """
        RRF融合，支持策略权重
        
        Args:
            original_results: 原始查询结果
            expanded_results_list: 扩展查询结果列表
            expanded_queries_info: 扩展查询信息（包含strategy和relevance_score）
            k: RRF参数
            strategy_weights: 策略权重字典
        """
        if strategy_weights is None:
            strategy_weights = {
                "combination_generation": 0.4,
                "synonym_replacement": 0.2,
                "term_expansion": 0.1
            }
        
        fused_scores = defaultdict(float)
        fusion_stats = {
            "original_contribution": 0,
            "strategy_contributions": defaultdict(int),
            "total_unique_docs": 0
        }
        
        # 1. 原始查询权重 - 最高权重
        original_weight = 1.0
        for docid, score, rank in original_results:
            rrf_score = original_weight * (1.0 / (k + rank))
            fused_scores[docid] += rrf_score
            fusion_stats["original_contribution"] += 1
        
        # 2. 扩展查询权重 - 结合relevance_score和strategy权重
        for i, expanded_results in enumerate(expanded_results_list):
            if i < len(expanded_queries_info):
                query_info = expanded_queries_info[i]
                
                # 获取相关性分数权重
                relevance_weight = query_info.get("relevance_score", 8.0) / 10.0
                
                # 获取策略权重
                strategy = query_info.get("strategy", "unknown")
                strategy_weight = strategy_weights.get(strategy, 0.5)
                
                # 综合权重：relevance_score × strategy_weight
                combined_weight = relevance_weight * strategy_weight
                
                for docid, score, rank in expanded_results:
                    rrf_score = combined_weight * (1.0 / (k + rank))
                    fused_scores[docid] += rrf_score
                
                fusion_stats["strategy_contributions"][strategy] += len(expanded_results)
            else:
                # 如果没有查询信息，使用默认权重
                default_weight = 0.5
                for docid, score, rank in expanded_results:
                    rrf_score = default_weight * (1.0 / (k + rank))
                    fused_scores[docid] += rrf_score
                
                fusion_stats["strategy_contributions"]["unknown"] += len(expanded_results)
        
        # 统计信息
        fusion_stats["total_unique_docs"] = len(fused_scores)
        
        sorted_docs = sorted(fused_scores.items(), key=lambda x: x[1], reverse=True)
        return [(docid, score) for docid, score in sorted_docs], fusion_stats
    
    def get_semantic_similarity(self, query, doc_ids):
        """
        计算查询与文档的语义相似度
        
        Args:
            query: 查询文本
            doc_ids: 文档ID列表
            
        Returns:
            dict: {doc_id: similarity_score}
        """
        if not doc_ids:
            return {}
        
        # 编码查询
        query_embedding = self.semantic_model.encode([query], normalize_embeddings=True)
        
        similarities = {}
        
        for doc_id in doc_ids:
            doc_id_str = str(doc_id)
            if doc_id_str in self.pmid_to_batch_idx:
                doc_idx = self.pmid_to_batch_idx[doc_id_str]
                
                try:
                    # 从FAISS索引中获取文档向量
                    doc_vector = self.faiss_index.reconstruct(doc_idx)
                    doc_vector = doc_vector.reshape(1, -1)
                    
                    # 计算余弦相似度
                    similarity = np.dot(query_embedding, doc_vector.T).flatten()[0]
                    similarities[doc_id] = float(similarity)
                    
                except Exception as e:
                    print(f"Error getting similarity for doc {doc_id}: {e}")
                    similarities[doc_id] = 0.0
            else:
                # 如果找不到文档，给予默认分数
                similarities[doc_id] = 0.0
        
        return similarities
    
    def semantic_reranking(self, query, candidate_docs_with_scores, top_k=100, rerank_top_n=200):
        """
        基于预计算嵌入的语义重排序
        
        Args:
            query: 原始查询
            candidate_docs_with_scores: RRF融合后的候选文档 [(docid, rrf_score), ...]
            top_k: 最终返回的文档数量
            rerank_top_n: 参与重排序的文档数量
        """
        if not candidate_docs_with_scores:
            return []
        
        # 只对前N个文档进行重排序
        docs_to_rerank = candidate_docs_with_scores[:rerank_top_n]
        remaining_docs = candidate_docs_with_scores[rerank_top_n:]
        
        if not docs_to_rerank:
            return [docid for docid, _ in candidate_docs_with_scores[:top_k]]
        
        # 获取参与重排序的文档ID
        doc_ids_to_rerank = [docid for docid, _ in docs_to_rerank]
        
        # 计算语义相似度
        similarities = self.get_semantic_similarity(query, doc_ids_to_rerank)
        
        # 归一化RRF分数
        rrf_scores = [score for _, score in docs_to_rerank]
        max_rrf_score = max(rrf_scores) if rrf_scores else 1.0
        
        # 重排序：组合语义相似度和RRF分数
        reranked_docs = []
        for docid, rrf_score in docs_to_rerank:
            semantic_score = similarities.get(docid, 0.0)
            normalized_rrf = rrf_score / max_rrf_score
            
            # 组合分数：语义相似度80% + RRF分数20%
            combined_score = 0.5 * semantic_score + 0.5 * normalized_rrf
            reranked_docs.append((docid, combined_score))
        
        # 按组合分数排序
        reranked_docs.sort(key=lambda x: x[1], reverse=True)
        reranked_doc_ids = [docid for docid, _ in reranked_docs]
        
        # 添加未参与重排序的文档
        remaining_doc_ids = [docid for docid, _ in remaining_docs]
        final_doc_ids = reranked_doc_ids + remaining_doc_ids
        
        return final_doc_ids[:top_k]
    
    def process_queries(self, test_jsonl, query_file, output_file, 
                       docs_per_query=200, final_top_k=100, rrf_k=60, rerank_top_n=200,
                       strategy_weights=None):
        """
        处理查询：RRF融合 + FAISS语义重排序
        """
        if strategy_weights is None:
            strategy_weights = {
                "combination_generation": 0.4,
                "synonym_replacement": 0.2,
                "term_expansion": 0.1
            }
        
        # 策略映射
        strategy_mappings = {
            "combination_generation": ["reference-evolved combination v1", "reference-evolved combination v2", "reference-evolved combination v3"],
            "synonym_replacement": ["reference-based synonym replacement v1", "reference-based synonym replacement v2"],
            "term_expansion": ["reference-guided term addition v1", "reference-guided term addition v2"],
        }
        strategy_new = {}
        for key, value in strategy_mappings.items():
            for item in value:
                strategy_new[item] = key
        
        # 加载数据
        print("Loading test data...")
        with open(test_jsonl, 'r', encoding='utf-8') as f:
            test_data = json.load(f)
        test_data = test_data['questions']
        
        print("Loading expanded queries...")
        with open(query_file, "r", encoding="utf-8") as f:
            all_queries = json.load(f)
        
        # 映射策略名称
        for item in all_queries:
            for query in item.get("expanded_queries", []):
                if isinstance(query, dict):
                    old_strategy = query.get("strategy")
                    query["strategy"] = strategy_new.get(old_strategy, old_strategy)
        
        results = []
        all_fusion_stats = []
        
        print(f"Processing {len(all_queries)} queries with strategy-weighted RRF + FAISS reranking...")
        print(f"Strategy weights: {strategy_weights}")
        
        for item in tqdm(all_queries, desc="RRF + FAISS Reranking"):
            original_query = item["original_query"]
            
            # 1. BM25检索
            original_results = self.search_with_scores(original_query, k=docs_per_query)
            
            # 2. 扩展查询检索
            expanded_results_list = []
            expanded_queries_info = []
            
            for expanded_query_info in item.get("expanded_queries", []):
                if isinstance(expanded_query_info, dict):
                    query_text = expanded_query_info["query"]
                    expanded_queries_info.append(expanded_query_info)
                else:
                    query_text = expanded_query_info
                    expanded_queries_info.append({
                        "query": query_text,
                        "relevance_score": 8.0,
                        "strategy": "unknown"
                    })
                
                expanded_result = self.search_with_scores(query_text, k=docs_per_query)
                expanded_results_list.append(expanded_result)
            
            # 3. RRF融合（包含策略权重）
            fused_candidates, fusion_stats = self.rrf_fusion(
                original_results,
                expanded_results_list,
                expanded_queries_info,
                k=rrf_k,
                strategy_weights=strategy_weights
            )
            all_fusion_stats.append(fusion_stats)
            
            # 4. FAISS语义重排序
            final_doc_ids = self.semantic_reranking(
                original_query,
                fused_candidates,
                top_k=final_top_k,
                rerank_top_n=rerank_top_n
            )
            
            # 5. 保存结果
            result_item = {
                "query_id": item["query_id"],
                "query": original_query,
                "expanded_queries_count": len(expanded_queries_info),
                "document_ids": final_doc_ids,
                "num_documents": len(final_doc_ids),
                "fusion_stats": fusion_stats
            }
            
            results.append(result_item)
            
            # 打印第一个查询的详细信息
            if len(results) == 1:
                print(f"\nFirst query processed:")
                print(f"  Query: {original_query[:100]}...")
                print(f"  Expanded queries: {len(expanded_queries_info)}")
                print(f"  RRF candidates: {len(fused_candidates)}")
                print(f"  Final documents: {len(final_doc_ids)}")
                print(f"  Fusion stats:")
                print(f"    Original contribution: {fusion_stats['original_contribution']}")
                print(f"    Strategy contributions: {dict(fusion_stats['strategy_contributions'])}")
                print(f"    Total unique docs: {fusion_stats['total_unique_docs']}")
        
        # 保存结果
        output_data = {
            "metadata": {
                "total_queries": len(results),
                "method": "RRF_fusion_with_strategy_weights_and_FAISS_reranking",
                "docs_per_query": docs_per_query,
                "rrf_k": rrf_k,
                "final_top_k": final_top_k,
                "rerank_top_n": rerank_top_n,
                "strategy_weights": strategy_weights,
                "faiss_index_size": self.faiss_index.ntotal if self.faiss_index else 0
            },
            "results": results,
            "fusion_statistics": all_fusion_stats
        }
        
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(output_data, f, ensure_ascii=False, indent=2)
        
        print(f"\n✅ Results saved to {output_file}")
        print(f"📊 Processed {len(results)} queries")
        
        # 统计策略贡献
        total_strategy_contributions = defaultdict(int)
        for stats in all_fusion_stats:
            for strategy, count in stats['strategy_contributions'].items():
                total_strategy_contributions[strategy] += count
        
        print(f"📈 Strategy contributions across all queries:")
        for strategy, count in total_strategy_contributions.items():
            print(f"    {strategy}: {count} contributions")
        
        return results


def main():
    """主函数"""
    import torch
    import os
    
    # 设置GPU
    os.environ["CUDA_VISIBLE_DEVICES"] = "0"
    
    # 文件路径
    bm25_index_dir = f"/mnt/29T_HardDisk/chengrongfeng_private/AIQE/RAG_baseline/bm25_index"
    faiss_index_dir = "AIQE/RAG_baseline/sentence_bert_index"
    model_path = '/mnt/29T_HardDisk/llm/all-MiniLM-L6-v2'    
    # 初始化检索系统
    print("🚀 Initializing RRF + FAISS Reranking System...")
    retrieval_system = RetrievalWithFaissReranking(
        index_dir=bm25_index_dir,
        faiss_index_dir=faiss_index_dir,
        model_path=model_path,
        device="cuda"
    )
    
    for index in range(1,5):
        query_file = f"AIQE/KGQE-main/test_expanded_queries/all_queries_{index}.json"
        output_file = f"AIQE/KGQE-main/retrieve_results/rrf_faiss_rerank_results_{index}.json"
        test_jsonl = f"/mnt/29T_HardDisk/chengrongfeng_private/AIQE/BioASQ_data/Task12BGoldenEnriched/12B{index}_golden.json"
        
        # 执行检索和重排序
        results = retrieval_system.process_queries(
            test_jsonl=test_jsonl,
            query_file=query_file,
            output_file=output_file,
            docs_per_query=200,      # BM25检索200个候选
            final_top_k=100,         # 最终返回100个
            rrf_k=45,                # RRF参数
            rerank_top_n=200,        # 重排序前50个
            strategy_weights={       # 策略权重设置
                "combination_generation": 0.2,
                "synonym_replacement": 0.3,
                "term_expansion": 0.1
            }
        )
        
        print("🎉 RRF + FAISS Semantic Reranking completed!")


if __name__ == "__main__":
    main()