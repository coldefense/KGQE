# UMLS Medical Query Enhancement Pipeline

## Overview
A production-ready system for enhancing medical queries using UMLS (Unified Medical Language System) REST API with UMLS_RL strategy implementation. **Now API-only** - no local UMLS files required.

## Quick Start

### 1. Installation
```bash
pip install requests openai  # openai for LLM query generation
```

### 2. Basic Usage
```bash
# API-only mode (recommended)
python main.py "patient presents with headache and fever"

# Detailed output
python main.py "patient presents with headache and fever" --detailed

# Custom API key (optional)
python main.py "patient presents with headache and fever" --apikey your-umls-api-key

# Iterative query optimization (6-round loop enhancement)
python main.py "patient presents with headache and fever" --iterative

# Combined iterative mode with export
python main.py "diabetes treatment" --iterative --export results.json
```

### 3. Help
```bash
python main.py --help
```

## System Architecture

### Standard Mode
```
Input Query → Entity Linking → Entity Expansion (UMLS REST API) → LLM Query Generation → Enhanced Queries
                                       ↓
                                   C_0.json (四类扩展结果)
```

### Iterative Mode (--iterative)
```
Round 1: q_0 → [Pipeline] → q_1_best (score: S1)
Round 2: q_0 + q_1_best → [Pipeline] → q_2_best (score: S2)  
Round 3: q_0 + q_2_best → [Pipeline] → q_3_best (score: S3)
...
Round n: Stop when S_n < S_(n-1) or reach 6 rounds max
Final: Return best performing round results
```

## Files Structure

### Core Pipeline
- `main.py` - Main pipeline orchestrator (API-only)
- `entity_linker.py` - Medical entity extraction  
- `entity_expand/entity_expand.py` - UMLS REST API-based entity expansion
- `query_generation/query_generation.py` - LLM-based query enhancement

### Legacy Files
- `entity_expand/entity_expand_legacy.py` - Deprecated local file version

### Configuration & Data
- `UMLS_RL.json` - Entity expansion strategy configuration
- `prompt.md` - LLM prompt templates for query generation
- `requirements.txt` - Dependencies
- `DEPLOYMENT.md` - Detailed deployment guide

### Output Files
- `C_0.json` - Entity expansion results (four categories)
- Various query enhancement outputs

## Key Features

### UMLS REST API Integration
- **API-Only Architecture**: Uses UMLS REST API exclusively, no local files needed
- **Built-in API Key**: Hardcoded UMLS API key for immediate use
- **Automatic Authentication**: TGT + Service Ticket authentication handled automatically
- **Real-time Data**: Always uses the latest UMLS knowledge base

### UMLS_RL Strategy Implementation
- **严格策略遵循**: 完全按照 UMLS_RL.json 定义的三种策略执行
- **四类分类输出**: 
  - `original_query_concepts` - 原始查询概念
  - `synonym_expansion` - 同义词拓展 (from UMLS API atoms/relations)
  - `hierarchical_expansion` - 层次拓展 (parent/child relations)
  - `relational_path_expansion` - 关系路径拓展 (semantic relations)
- **自动文件保存**: 结果自动保存到 C_0.json

### LLM Query Generation  
- **OpenAI Integration**: Uses GPT models for intelligent query generation
- **Structured Prompts**: Template-based prompts from prompt.md
- **Multiple Strategies**: Diverse query enhancement approaches
- **UMLS-aware**: Leverages expanded medical entities for better queries
- **Best 4 Selection**: Returns top 4 semantically evaluated and ranked queries

### Iterative Loop Optimization
- **固定6轮最大迭代**: Automatic iterative refinement with 6-round maximum
- **智能停止条件**: Auto-stops when scores decrease (convergence detection)
- **累积查询构建**: Each round combines original query with previous best result
- **分数导向优化**: Uses semantic evaluation scores to guide iteration decisions
- **完整历史记录**: Tracks all rounds with score progression and final optimization summary

### System Features
- **Zero Configuration**: Works out-of-the-box with built-in API key
- **Fallback Mode**: Graceful degradation when API is unavailable
- **Graceful Error Handling**: Robust error handling for network/API issues
- **Production Ready**: Clean, deployable code with comprehensive logging
- **Detailed Reporting**: Complete pipeline status and statistics

## Dependencies

### Required
- `requests>=2.25.0` (for UMLS REST API calls)
- `openai>=1.0.0` (for LLM query generation)

### Optional
- `scispacy>=0.5.1` (for better entity linking)
- `spacy>=3.4.0` (NLP processing)

### API Keys
- **UMLS API**: Built-in key included, or get your own from https://uts.nlm.nih.gov/uts/signup-login
- **OpenAI API**: Required for LLM query generation (set OPENAI_API_KEY env var)

## Output Format

### Pipeline Output
The system generates JSON output with:
- Original query
- Extracted entities with CUIs
- UMLS REST API-expanded entities (four categories)
- LLM-generated enhanced queries (multiple strategies)
- Coverage statistics and API availability status

### C_0.json Entity Expansion Output
```json
{
  "original_query_concepts": [
    {
      "cui": "C0027051",
      "text": "myocardial infarction",
      "relation_type": "original",
      "expansion_type": "original_query_concepts",
      "source": "query"
    }
  ],
  "synonym_expansion": [
    {
      "cui": "C0027051",
      "text": "heart attack", 
      "relation_type": "synonym",
      "expansion_type": "synonym_expansion",
      "source": "umls_api_atoms"
    }
  ],
  "hierarchical_expansion": [
    {
      "cui": "C0018799",
      "text": "Heart Diseases",
      "relation_type": "parent",
      "expansion_type": "hierarchical_expansion",
      "source": "umls_api_relations"
    }
  ],
  "relational_path_expansion": [
    {
      "cui": "C0003232", 
      "text": "Anticoagulants",
      "relation_type": "may_treat",
      "expansion_type": "relational_path_expansion",
      "source": "umls_api_relations"
    }
  ],
  "expansion_statistics": {
    "original_count": 1,
    "synonym_count": 1,
    "hierarchical_count": 1,
    "relational_path_count": 1,
    "total_expanded_count": 4
  },
  "expansion_method": "umls_api",
  "umls_api_available": true,
  "timestamp": "2025-01-27T10:30:45.123456"
}
```

## Module Documentation

### Entity Expansion
- **Path**: `entity_expand/`
- **Implementation**: UMLS REST API-based with built-in authentication
- **Strategy**: UMLS_RL.json configuration-driven
- **Output**: C_0.json with four-category classification
- **Documentation**: See `entity_expand/README.md`

### Query Generation  
- **Path**: `query_generation/`
- **Implementation**: OpenAI LLM-based with structured prompts
- **Strategies**: Multiple query enhancement approaches
- **Documentation**: See `query_generation/README.md`

## Configuration

### UMLS_RL.json Strategy File
Defines three expansion strategies:
1. **Synonym Expansion**: SY, same_as, mapped_to relations
2. **Hierarchical Expansion**: PAR, CHD, isa relations  
3. **Relational Path Expansion**: 15 semantic relationships

## Deployment

See `DEPLOYMENT.md` for complete deployment instructions including:
- Server setup
- Configuration points
- API integration
- Performance tuning
- Security considerations

## Usage Examples

### Basic API Usage
```bash
# Simple query with built-in API key
python main.py "patient with diabetes"

# Detailed output
python main.py "chest pain and fever" --detailed

# Iterative optimization mode (6-round loop)
python main.py "hypertension treatment" --iterative

# Combined iterative mode with detailed output and export
python main.py "acute chest pain diagnosis" --iterative --detailed --export results.json

# Export results
python main.py "hypertension treatment" --export results.json
```

### Python API
```python
from main import UMLSAPIQueryPipeline

# Initialize with built-in API key
pipeline = UMLSAPIQueryPipeline()

# Or with custom API key
pipeline = UMLSAPIQueryPipeline(umls_api_key="your-api-key")

# Standard single-pass processing
result = pipeline.process_query("patient with diabetes", detailed_output=True)

# Iterative optimization processing (6-round loop)
iterative_result = pipeline.process_iterative_query("patient with diabetes", detailed_output=True)

# Export results
pipeline.export_results(result, "my_results.json")
pipeline.export_results(iterative_result, "iterative_results.json")
```

### Entity Expansion Only
```python
from entity_expand.entity_expand import EntityExpander

# Initialize with built-in API key
expander = EntityExpander()

# Process entities
entities = [{"text": "diabetes", "cuis": [{"cui": "C0011849"}]}]
result = expander.process_entities(entities)  # Saves to C_0.json
```

## Performance Notes

- **API Rate Limits**: Built-in rate limiting for UMLS API calls (100ms delay)
- **Network Dependency**: Requires stable internet connection for API access
- **Authentication**: Automatic TGT + Service Ticket handling
- **Caching**: API responses cached during single pipeline run
- **Output files**: C_0.json automatically saved with timestamp
- **Fallback Mode**: Graceful degradation when API is unavailable
- **Iterative Mode**: 6-round maximum with intelligent early stopping when scores decrease
- **Processing Time**: Iterative mode takes ~6x longer than standard mode but provides optimized results