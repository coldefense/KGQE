import main
import os
os.environ["JAVA_HOME"] = "/mnt/29T_HardDisk/chengrongfeng_private/openlogic-openjdk-21.0.5+11-linux-x64"
import json
from tqdm import tqdm
from pyserini.search.lucene import LuceneSearcher
from collections import defaultdict
import math

# 加载现有索引并执行检索，返回文档ID和分数
def search_with_scores(index_dir, query, k=100):
    """
    执行BM25检索并返回文档ID和对应的分数
    
    Args:
        index_dir: 索引目录
        query: 查询文本
        k: 返回的文档数量
    
    Returns:
        list: 包含(docid, score, rank)元组的列表，rank从1开始
    """
    searcher = LuceneSearcher(index_dir)
    searcher.set_bm25(k1=1.5, b=0.75)  # 设置 BM25 参数
    hits = searcher.search(query, k=k)
    return [(hit.docid, hit.score, rank+1) for rank, hit in enumerate(hits)]


def rrf_fusion_with_relevance_weights(original_results, expanded_results_list, expanded_queries_info, k=60, final_top_k=100):
    """
    使用RRF进行结果融合，结合relevance_score作为权重
    
    Args:
        original_results: 原始查询的检索结果 [(docid, score, rank), ...]
        expanded_results_list: 扩展查询的检索结果列表 [[(docid, score, rank), ...], ...]
        expanded_queries_info: 扩展查询信息，包含relevance_score
        k: RRF参数，默认60
        final_top_k: 最终返回的文档数量
    
    Returns:
        list: 融合后按RRF分数排序的文档ID列表
    """
    fused_scores = defaultdict(float)
    
    # 1. 处理原始查询结果 - 给予固定权重1.0
    original_weight = 1.0
    for docid, score, rank in original_results:
        rrf_score = original_weight * (1.0 / (k + rank))
        fused_scores[docid] += rrf_score
    
    # 2. 处理每个扩展查询结果
    for i, expanded_results in enumerate(expanded_results_list):
        if i < len(expanded_queries_info):
            # 使用relevance_score作为权重，归一化到0-1范围
            relevance_weight = expanded_queries_info[i]["relevance_score"] / 10.0
            
            for docid, score, rank in expanded_results:
                rrf_score = relevance_weight * (1.0 / (k + rank))
                fused_scores[docid] += rrf_score
        else:
            # 如果没有relevance_score信息，使用默认权重0.8
            default_weight = 0.8
            for docid, score, rank in expanded_results:
                rrf_score = default_weight * (1.0 / (k + rank))
                fused_scores[docid] += rrf_score
    
    # 3. 按RRF分数排序并返回top-k文档ID
    sorted_docs = sorted(fused_scores.items(), key=lambda x: x[1], reverse=True)
    return [docid for docid, _ in sorted_docs[:final_top_k]]


def advanced_rrf_fusion(original_results, expanded_results_list, expanded_queries_info, 
                       k=60, final_top_k=100, strategy_weights=None):
    """
    高级RRF融合，支持策略级别的权重调整
    
    Args:
        original_results: 原始查询的检索结果
        expanded_results_list: 扩展查询的检索结果列表
        expanded_queries_info: 扩展查询信息
        k: RRF参数
        final_top_k: 最终返回的文档数量
        strategy_weights: 按策略类型设置的权重字典，如 {"combination_generation": 1.0, "synonym_replacement": 0.8}
    
    Returns:
        list: 融合后的文档ID列表
        dict: 融合统计信息
    """
    fused_scores = defaultdict(float)
    fusion_stats = {
        "original_contribution": 0,
        "strategy_contributions": defaultdict(int),
        "total_unique_docs": 0
    }
    
    # 1. 处理原始查询 - 最高权重
    original_weight = 1  # 给原始查询稍高权重
    for docid, score, rank in original_results:
        rrf_score = original_weight * (1.0 / (k + rank))
        fused_scores[docid] += rrf_score
        fusion_stats["original_contribution"] += 1
    
    # 2. 处理扩展查询
    for i, expanded_results in enumerate(expanded_results_list):
        if i < len(expanded_queries_info):
            query_info = expanded_queries_info[i]
            
            # 计算综合权重：relevance_score × strategy_weight
            relevance_weight = query_info["relevance_score"] / 10.0
            strategy = query_info.get("strategy", "unknown")
            strategy_weight = strategy_weights.get(strategy, 0.5)
            
            # 综合权重
            combined_weight = relevance_weight * strategy_weight
            
            for docid, score, rank in expanded_results:
                rrf_score = combined_weight * (1.0 / (k + rank))
                fused_scores[docid] += rrf_score
            
            fusion_stats["strategy_contributions"][strategy] += len(expanded_results)
    
    # 3. 排序并返回结果
    sorted_docs = sorted(fused_scores.items(), key=lambda x: x[1], reverse=True)
    final_doc_ids = [docid for docid, _ in sorted_docs[:final_top_k]]
    
    fusion_stats["total_unique_docs"] = len(fused_scores)
    fusion_stats["final_returned_docs"] = len(final_doc_ids)
    
    return final_doc_ids, fusion_stats


def process_bioasq_test_set_rrf(test_jsonl, index_dir, output_file, query_file,
                               docs_per_query=100, final_top_k=100, 
                               rrf_k=60, use_advanced_fusion=True):
    """
    使用RRF处理BioASQ测试集
    
    Args:
        test_jsonl: BioASQ测试集JSON文件路径
        index_dir: Lucene索引目录
        output_file: 输出结果文件路径
        docs_per_query: 每个查询检索的文档数量
        final_top_k: 最终返回的文档数量
        rrf_k: RRF参数k
        use_advanced_fusion: 是否使用高级融合策略
    """
    # 加载 BioASQ 测试集
    with open(test_jsonl, 'r', encoding='utf-8') as f:
        test_data = json.load(f)
    
    test_data = test_data['questions']
    
    # 直接读取扩展好的query
    with open(query_file, "r", encoding="utf-8") as f:
        all_queries = json.load(f)
        
    strategy_mappings = {
        "combination_generation": ["reference-evolved combination v1", "reference-evolved combination v2", "reference-evolved combination v3"],
        "synonym_replacement": ["reference-based synonym replacement v1", "reference-based synonym replacement v2"],
        "term_expansion": ["reference-guided term addition v1", "reference-guided term addition v2"],
    }
    strategy_new = {}
    for key, value in strategy_mappings.items():
        for item in value:
            strategy_new[item] = key
        
    for item in all_queries:
        for query in item["expanded_queries"]:
            query["strategy"] = strategy_new.get(query["strategy"])

    results = []
    fusion_statistics = []
    
    # 策略权重设置
    strategy_weights = {
        "combination_generation": 0.2,
        "synonym_replacement": 0.3,
        "term_expansion": 0.1
    }
    
    print(f"开始处理 {len(all_queries)} 个查询...")
    print(f"RRF参数: k={rrf_k}, 最终返回文档数: {final_top_k}")
    print(f"使用{'高级' if use_advanced_fusion else '基础'}融合策略")
    
    # 执行检索和RRF融合
    for item in tqdm(all_queries, desc="执行RRF融合检索"):
        # 1. 对原始查询执行检索
        original_query = item["original_query"]
        original_search_results = search_with_scores(
            index_dir, 
            original_query, 
            k=docs_per_query
        )
        
        # 2. 对每个扩展查询执行检索
        expanded_search_results = []
        expanded_queries_info = []
        
        for expanded_query_info in item.get("expanded_queries", []):
            if isinstance(expanded_query_info, dict):
                # 如果是完整的查询信息（包含relevance_score等）
                query_text = expanded_query_info["query"]
                expanded_queries_info.append(expanded_query_info)
            else:
                # 如果只是查询文本
                query_text = expanded_query_info
                # 创建默认的查询信息
                expanded_queries_info.append({
                    "query": query_text,
                    "relevance_score": 8.0,  # 默认相关性分数
                    "strategy": "unknown"
                })
            
            expanded_result = search_with_scores(
                index_dir, 
                query_text, 
                k=docs_per_query
            )
            expanded_search_results.append(expanded_result)
        
        # 3. 使用RRF融合
        if use_advanced_fusion:
            merged_doc_ids, fusion_stats = advanced_rrf_fusion(
                original_search_results,
                expanded_search_results,
                expanded_queries_info,
                k=rrf_k,
                final_top_k=final_top_k,
                strategy_weights=strategy_weights
            )
            fusion_statistics.append(fusion_stats)
        else:
            merged_doc_ids = rrf_fusion_with_relevance_weights(
                original_search_results,
                expanded_search_results, 
                expanded_queries_info,
                k=rrf_k,
                final_top_k=final_top_k
            )
        
        # 4. 格式化结果
        result_item = {
            "query_id": item["query_id"],
            "query": original_query,
            "expanded_queries": [info["query"] for info in expanded_queries_info],
            "document_ids": merged_doc_ids,
            "num_documents": len(merged_doc_ids),
            "fusion_method": "RRF_with_relevance_weights",
            "rrf_parameters": {
                "k": rrf_k,
                "final_top_k": final_top_k,
                "docs_per_query": docs_per_query
            }
        }
        
        # 保存扩展查询的完整信息
        if expanded_queries_info:
            result_item["expanded_queries_info"] = expanded_queries_info
        
        results.append(result_item)
        
        # 打印第一个结果的详细信息
        if len(results) == 1:
            print(f"\n第一个查询的RRF融合结果:")
            print(f"  查询ID: {item['query_id']}")
            print(f"  原始查询: {original_query}")
            print(f"  扩展查询数量: {len(expanded_queries_info)}")
            print(f"  最终文档数: {len(merged_doc_ids)}")
            if use_advanced_fusion and fusion_statistics:
                stats = fusion_statistics[0]
                print(f"  融合统计:")
                print(f"    原始查询贡献: {stats['original_contribution']} 文档")
                print(f"    总唯一文档数: {stats['total_unique_docs']}")
                for strategy, count in stats['strategy_contributions'].items():
                    print(f"    {strategy}: {count} 文档")
    
    # 保存结果
    output_data = {
        "metadata": {
            "total_queries": len(results),
            "fusion_method": "RRF_with_relevance_weights",
            "rrf_k": rrf_k,
            "final_top_k": final_top_k,
            "docs_per_query": docs_per_query,
            "use_advanced_fusion": use_advanced_fusion,
            "strategy_weights": strategy_weights if use_advanced_fusion else None
        },
        "results": results
    }
    
    if use_advanced_fusion:
        output_data["fusion_statistics"] = fusion_statistics
    
    with open(output_file, 'w', encoding='utf-8') as out_f:
        json.dump(output_data, out_f, ensure_ascii=False, indent=2)
    
    # 输出统计信息
    print(f"\nRRF融合完成！结果已保存到 {output_file}")
    print(f"处理了 {len(results)} 个查询")
    
    doc_counts = [len(result["document_ids"]) for result in results]
    print(f"平均文档数: {sum(doc_counts) / len(doc_counts):.2f}")
    print(f"最小文档数: {min(doc_counts)}")
    print(f"最大文档数: {max(doc_counts)}")
    
    if use_advanced_fusion and fusion_statistics:
        # 策略贡献统计
        total_strategy_contributions = defaultdict(int)
        for stats in fusion_statistics:
            for strategy, count in stats['strategy_contributions'].items():
                total_strategy_contributions[strategy] += count
        
        print(f"\n策略贡献统计:")
        for strategy, count in total_strategy_contributions.items():
            print(f"  {strategy}: {count} 次贡献")


# 示例运行
if __name__ == "__main__":
    index = 1
    test_jsonl = f"/mnt/29T_HardDisk/chengrongfeng_private/AIQE/BioASQ_data/Task12BGoldenEnriched/12B{index}_golden.json"
    index_dir = f"/mnt/29T_HardDisk/chengrongfeng_private/AIQE/RAG_baseline/bm25_index"
    output_file = f"AIQE/KGQE-main/retrieve_results/KGQE_bm25_rrf_results_{index}.json"
    query_file = f"AIQE/KGQE-main/test_expanded_queries/all_queries_{index}.json"

    # 使用RRF处理 BioASQ 测试集
    process_bioasq_test_set_rrf(
        test_jsonl, 
        index_dir, 
        output_file,
        query_file,
        docs_per_query=200,        # 每个查询检索200个文档
        final_top_k=100,          # 最终返回100个文档
        rrf_k=80,                 # RRF参数k
        use_advanced_fusion=True   # 使用高级融合策略
    )
    
    print("RRF融合完成!")