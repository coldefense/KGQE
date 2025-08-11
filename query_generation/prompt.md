### Medical Query Generation with Reference Context

Given the **original query** ${q0}, the **reference query** ${q_best}, and the **expanded concept set** ${C0}, generate diversified candidate queries using the following strategies:

#### Context Information:
- **Original Query**: ${q0} (the initial user query)
- **Reference Query**: ${q_best} (high-quality query for reference, may be empty for first iteration)
- **Expanded Concepts**: ${C0} (UMLS-expanded medical concepts)

#### Generation Strategies:

1. **Synonym Replacement**: Replace entities in the original query with their synonyms found in **${C0}**.

2. **Term Addition**: Add related concepts from **${C0}** to the original query to form enhanced medical queries.
   - Consider both the original query and reference query context
   - Focus on medical relevance and specificity

3. **Combination Generation**: Generate comprehensive queries by combining elements from:
   - Original query concepts
   - Reference query insights (if available)
   - Hierarchical concepts (hypernyms/hyponyms) from **${C0}**
   - Semantically related concepts from **${C0}**
   - **Please generate 3 different queries using this combination strategy**

#### Guidelines:
- Each expanded concept should be used **at most once** per query
- Maintain medical accuracy and clinical relevance
- If reference query is provided, use it to inform query improvement direction
- Generate queries that are more specific and clinically useful than the original

#### Output Format:
Please output exactly 6 queries in the following JSON array format:

```json
[
  {
    "strategy": "original query",
    "query": "${q0}"
  },
  {
    "strategy": "synonym replacement", 
    "query": "<enhanced query using synonym replacement>"
  },
  {
    "strategy": "term addition",
    "query": "<enhanced query using term addition>"
  },
  {
    "strategy": "combination generation",
    "query": "<comprehensive query combining multiple concepts - 1>"
  },
  {
    "strategy": "combination generation", 
    "query": "<comprehensive query combining multiple concepts - 2>"
  },
  {
    "strategy": "combination generation",
    "query": "<comprehensive query combining multiple concepts - 3>"
  }
]
```