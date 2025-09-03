import json
from tqdm import tqdm
from pyserini.search.lucene import LuceneSearcher
index_dir = "/mnt/29T_HardDisk/chengrongfeng_private/AIQE/RAG_baseline/bm25_index"  # 已构建的索引目录

# 加载现有索引并执行检索
def search_top100(index_dir, query, k=20):
    # 加载 Lucene 索引
    searcher = LuceneSearcher(index_dir)
    searcher.set_bm25(k1=1.5, b=0.75)  # 设置 BM25 参数
    hits = searcher.search(query, k=k)
    return [hit.docid for hit in hits]

with open("AIQE/BioASQ_data/Task12BGoldenEnriched/12B1_golden.json", "r", encoding="utf-8") as f:
    golden_data = json.load(f)["questions"]

with open("all_queries_1.json", "r", encoding="utf-8") as f:
    query_data = json.load(f)

hits = []
no_hit = 0
for item in query_data:
    query_id = item["query_id"]
    original_result = search_top100(index_dir, item["original_query"], k=100)

    for expanded_query in item["expanded_queries"]: # 一个original query
        expanded_result = search_top100(index_dir, expanded_query["query"], k=200)

        # 计算原始查询和扩展查询的结果差异
        added = set(expanded_result) - set(original_result)
        # print(added)
        
        for t in golden_data:
            if t["id"] == query_id:
                ans = t["documents"]
                break
        if not ans:
            print("error")
            
        hit_index = []
        for doc in added:
            # print(f"http://www.ncbi.nlm.nih.gov/pubmed/{doc}")
            if f"http://www.ncbi.nlm.nih.gov/pubmed/{doc}" in ans:
                hit_index.append(next(i for i, s in enumerate(ans) if f"http://www.ncbi.nlm.nih.gov/pubmed/{doc}" in s))
                
        hits.append({
            "query_id": query_id,
            "original": item["original_query"],
            "expanded_query": expanded_query["query"],
            "strategy": expanded_query["strategy"],
            "add_hit_index": hit_index
        })
        if len(hit_index) == 0:
            no_hit +=1
        
with open("hit_result.json", "w", encoding="utf-8") as f:
    json.dump(hits, f, ensure_ascii=False, indent=4)
print(hits)
print("无命中的query数量:", no_hit)
