# Query Generation Module

基于LLM API的医疗查询生成模块，使用UMLS扩展实体生成多样化的候选查询。

## 功能特性

- **LLM驱动查询生成**: 使用OpenAI API生成多样化的医疗查询
- **结构化提示模板**: 基于prompt.md中定义的策略生成查询
- **多种生成策略**: 
  - 原始查询保留
  - 同义词替换
  - 术语添加
  - 组合生成（3个变体）
- **智能回退机制**: API失败时的本地fallback策略
- **实体类型分析**: 自动分类症状、疾病、治疗、解剖等实体类型

## 安装依赖

```bash
pip install openai pandas
```

## 配置

### 环境变量设置
```bash
export OPENAI_API_KEY="your-api-key-here"
```

### 或在代码中配置
```python
generator = QueryGenerator(
    api_key="your-api-key", 
    base_url="custom-api-url",  # 可选
    model="gpt-3.5-turbo"       # 可选
)
```

## 使用方法

### 基本用法

```python
from query_generation import QueryGenerator

# 初始化生成器
generator = QueryGenerator()

# 准备原始查询和扩展实体
original_query = "患者出现头痛和发热"
expanded_entities = [
    {
        "cui": "C0000001",
        "text": "头痛",
        "relation_type": "original",
        "expansion_type": "original",
        "source": "umls_mrconso"
    },
    {
        "cui": "C0000001", 
        "text": "头疼",
        "relation_type": "synonym",
        "expansion_type": "synonym",
        "source": "umls_mrconso"
    }
]

# 生成查询
result = generator.process_query_generation(original_query, expanded_entities)
print(result)
```

### 命令行使用

```bash
# 使用环境变量中的API key
python query_generation.py "patient presents with headache and fever"

# 直接提供API key
python query_generation.py "patient presents with headache and fever" "your-api-key"
```

## 输出格式

```json
{
  "original_query": "患者出现头痛和发热",
  "generated_queries": [
    {
      "strategy": "original query",
      "query": "患者出现头痛和发热"
    },
    {
      "strategy": "synonym replacement", 
      "query": "患者出现头疼和发热"
    },
    {
      "strategy": "term addition",
      "query": "患者出现头痛和发热症状"
    },
    {
      "strategy": "combination generation",
      "query": "头疼发热患者的临床表现"
    }
  ],
  "query_count": 6,
  "entity_analysis": {
    "symptoms": ["头痛", "发热"],
    "conditions": [],
    "treatments": [],
    "anatomy": [],
    "other": []
  },
  "umls_entities_count": 2,
  "fallback_entities_count": 0,
  "umls_coverage": 1.0,
  "llm_model": "gpt-3.5-turbo"
}
```

## 提示模板

模块使用`prompt.md`中定义的提示模板，支持以下变量替换：
- `${q1}`: 原始查询
- `${C0}`: 格式化的扩展实体集合

## API接口

### QueryGenerator类

#### 初始化参数
- `api_key` (str, optional): OpenAI API密钥
- `base_url` (str, optional): API基础URL
- `model` (str): 使用的LLM模型，默认"gpt-3.5-turbo"

#### 主要方法

##### generate_queries(original_query, expanded_entities)
生成候选查询列表。

**参数:**
- `original_query` (str): 原始查询字符串
- `expanded_entities` (List[Dict]): UMLS扩展实体列表

**返回:**
- `List[Dict[str, str]]`: 包含strategy和query字段的查询列表

##### process_query_generation(original_query, expanded_entities)
处理完整的查询生成流程并返回结构化输出。

**参数:**
- `original_query` (str): 原始查询字符串  
- `expanded_entities` (List[Dict]): UMLS扩展实体列表

**返回:**
- `Dict[str, Any]`: 包含生成查询和分析信息的完整结果

## 实体格式

输入的扩展实体应包含以下字段：

```python
{
    "cui": "C0000001",           # UMLS概念唯一标识符
    "text": "头痛",              # 实体文本
    "relation_type": "synonym",  # 关系类型: original, synonym, parent, child等
    "expansion_type": "synonym", # 扩展类型: original, synonym, semantic, hierarchical等  
    "source": "umls_mrconso"     # 数据源
}
```

## 错误处理

- **API密钥未设置**: 抛出ValueError异常
- **API调用失败**: 自动切换到fallback策略生成基础查询
- **JSON解析失败**: 使用手动解析或返回默认结构

## 支持的LLM模型

- gpt-3.5-turbo (默认)
- gpt-4
- gpt-4-turbo
- 其他OpenAI兼容的模型

## 注意事项

1. 确保API密钥有足够的配额
2. 大量查询时注意API调用频率限制
3. 提示模板应保持JSON输出格式的一致性
4. 扩展实体质量直接影响生成查询的质量

## 故障排除

### 常见问题

**Q: API调用失败**
A: 检查网络连接、API密钥有效性和配额余额

**Q: 生成的查询质量不佳**  
A: 检查输入的扩展实体质量，调整提示模板或尝试更高级的模型

**Q: JSON解析错误**
A: 模块会自动处理解析失败，使用fallback机制确保基本功能

### 调试模式

设置环境变量启用详细日志：
```bash
export QUERY_GEN_DEBUG=1
```

## 更新日志

- v2.0.0: 迁移到LLM API驱动的查询生成
- v1.0.0: 基于规则的UMLS查询增强