## Task Objective

Generate 8 diversified medical queries by iteratively improving upon a **reference query** using expanded medical concepts. The goal is to create semantically distinct, clinically relevant queries that progressively enhance the reference query's medical specificity and coverage.

### Medical Query Generation with Reference Context

Given the **original query** ${q0}, the **reference query** ${q_best}, and the **expanded concept set** ${C0}, generate diversified candidate queries using reference-guided strategies:

#### Context Information:

- **Original Query**: ${q0} (the initial user query for context)
- **Reference Query**: ${q_best} (the baseline query to improve upon - ALL strategies must build from this)
- **Expanded Concepts**: ${C0} (UMLS-expanded medical concepts for enhancement)

#### Generation Strategies:

**IMPORTANT**: All strategies must use the **reference query** ${q_best} as the foundation. If ${q_best} is empty, use ${q0} as the baseline.

1. **Reference-Based Synonym Replacement (2 versions)**: 
   - **Version 1 - Conservative**: Start with the **reference query** ${q_best}, replace 1-2 key medical entities with their most clinically equivalent synonyms from **${C0}**, maintaining the reference query's core structure
   - **Version 2 - Comprehensive**: Start with the **reference query** ${q_best}, perform broader synonym replacement of multiple medical terms while preserving clinical intent and enhancing specificity

2. **Reference-Guided Term Addition (2 versions)**: 
   - **Version 1 - Targeted**: Begin with the **reference query** ${q_best}, add 1-2 highly specific medical concepts from **${C0}** that directly enhance diagnostic or therapeutic precision
   - **Version 2 - Contextual**: Begin with the **reference query** ${q_best}, add broader complementary medical concepts from **${C0}** that provide related pathological, anatomical, or clinical context
   - Both versions should avoid redundancy with existing terms in the reference query

3. **Reference-Evolved Combination Generation**: 
   - Use the **reference query** ${q_best} as the core foundation
   - Systematically integrate concepts from **${C0}** to create evolved versions:
     * **Version 1**: Add hierarchical concepts (hypernyms/hyponyms) to the reference
     * **Version 2**: Incorporate semantically related concepts that broaden clinical relevance
     * **Version 3**: Combine both approaches with selective synonym replacement
   - Each version should represent a distinct evolution path from the reference query

#### Guidelines:

- Each expanded concept should be used **at most once** per query
- Maintain medical accuracy and clinical relevance
- All generated queries must build upon the **reference query** ${q_best} as the foundation
- Generate queries that are more specific and clinically useful than the reference
- Ensure semantic diversity: each query should have distinct medical focus areas

#### Quality Control Requirements:

Before finalizing output, verify:

1. **No duplicate queries**: Each generated query must be semantically distinct
2. **No semantic confusion**: Avoid conflicting or contradictory medical concepts within a single query
3. **Reference alignment**: All queries should logically evolve from the reference query
4. **Clinical coherence**: Each query should represent a coherent medical search intent
5. **Concept uniqueness**: No repeated use of the same expanded concept across different queries

#### Output Format:

Please output exactly 8 queries in the following JSON array format:

```json
[
  {
    "strategy": "reference query",
    "query": "${q_best}"
  },
  {
    "strategy": "reference-based synonym replacement v1", 
    "query": "<conservative synonym replacement on reference>"
  },
  {
    "strategy": "reference-based synonym replacement v2", 
    "query": "<comprehensive synonym replacement on reference>"
  },
  {
    "strategy": "reference-guided term addition v1",
    "query": "<targeted term addition to reference>"
  },
  {
    "strategy": "reference-guided term addition v2",
    "query": "<contextual term addition to reference>"
  },
  {
    "strategy": "reference-evolved combination v1",
    "query": "<reference + hierarchical concepts from C0>"
  },
  {
    "strategy": "reference-evolved combination v2", 
    "query": "<reference + semantically related concepts from C0>"
  },
  {
    "strategy": "reference-evolved combination v3",
    "query": "<reference + mixed hierarchical/semantic concepts + selective synonyms>"
  }
]
```

**Final Validation**: Before submitting, ensure all 8 queries are semantically distinct, clinically coherent, and properly evolved from the reference query ${q_best}.