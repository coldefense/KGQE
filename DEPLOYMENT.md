# UMLS-based Medical Query Enhancement Pipeline - Deployment Guide

## Overview
This system provides medical query enhancement using UMLS (Unified Medical Language System) knowledge base. It processes medical queries through three sequential stages: entity linking, entity expansion, and query generation to produce semantically enriched medical queries.

## System Architecture
```
Input Query (q_0) → Entity Linker → Entity Expander → Query Generator → Enhanced Queries (q_1)
                         ↓              ↓               ↓
                   Medical Entities  UMLS Relations  3 Query Strategies
                   (with CUI codes) (synonyms/semantic) (original/synonym/enriched)
```

### Pipeline Stages
1. **Entity Linking**: Extract medical entities with UMLS CUI codes
2. **Entity Expansion**: Expand entities using UMLS knowledge (MRCONSO + MRREL)
3. **Query Generation**: Generate enhanced queries using three strategies

## Deployment Requirements

### 1. Environment Setup

#### Python Environment
- Python 3.8 or higher
- Virtual environment recommended

#### Directory Structure
```
your_deployment_folder/
├── main.py                    # Main pipeline script
├── entity_linker.py          # Entity linking module
├── entity_expand/            # Entity expansion module
│   └── entity_expand.py
├── query_generation/         # Query generation module
│   └── query_generation.py
├── requirements.txt          # Dependencies
└── data/                     # UMLS data directory (create this)
    ├── MRCONSO.RRF          # UMLS concepts file
    └── MRREL.RRF            # UMLS relations file
```

### 2. Dependencies Installation

#### Core Dependencies (Required)
```bash
# Essential for UMLS data processing
pip install pandas>=1.3.0
```

#### Enhanced Entity Linking (Optional but Recommended)
```bash
# Install scispacy for advanced medical entity recognition
pip install scispacy>=0.5.1
pip install spacy>=3.4.0

# Install scispacy biomedical model for medical entity linking
pip install https://s3-us-west-2.amazonaws.com/ai2-s2-scispacy/releases/v0.5.3/en_ner_bc5cdr_md-0.5.3.tar.gz
```

**Note**: The system works in fallback mode without scispaCy, using pattern-based entity extraction.

### 3. UMLS Data Setup

#### Download UMLS Data
1. Go to https://www.nlm.nih.gov/research/umls/
2. Register for a free UMLS account
3. Download UMLS Metathesaurus (Full Release)
4. Extract the following files to your `data/` directory:
   - `MRCONSO.RRF` (Concept Names and Sources)
   - `MRREL.RRF` (Related Concepts)

#### File Locations to Configure
- **MRCONSO.RRF**: Contains concept names and synonyms
- **MRREL.RRF**: Contains concept relationships

### 4. Configuration Points

#### System Modes
The system operates in three modes based on available dependencies:

1. **Full Mode** (UMLS + scispaCy)
   - Uses scispaCy for entity linking with UMLS CUI mapping
   - Performs comprehensive UMLS knowledge expansion
   - Generates high-quality semantic enhancements
   - Processing time: ~2-5 seconds per query

2. **Partial Mode** (UMLS only)
   - Uses pattern matching for entity extraction
   - Performs UMLS expansion on matched entities
   - Provides good semantic enhancement
   - Processing time: ~1-3 seconds per query

3. **Fallback Mode** (No UMLS data)
   - Uses pattern matching for entity extraction
   - Uses rule-based synonym expansion
   - Provides basic query enhancement
   - Processing time: ~100-200ms per query

#### Module Configuration

1. **Main Pipeline (`main.py`)**
   - No hardcoded paths - uses command line arguments
   - Supports graceful degradation based on available resources
   - Provides detailed logging and status reporting

2. **Entity Linker (`entity_linker.py`)**
   - **Primary method**: scispaCy with UMLS entity linker
   - **Fallback method**: Pattern matching for common medical terms
   - **Configuration**: Score threshold for entity confidence (default: 0.7)

3. **Entity Expander (`entity_expand/entity_expand.py`)**
   - **Primary method**: UMLS MRCONSO + MRREL data processing
   - **Fallback method**: Rule-based synonym expansion
   - **Configuration**: UMLS file paths provided via parameters

4. **Query Generator (`query_generation/query_generation.py`)**
   - **Three strategies**: Original, synonym enhancement, semantic enrichment
   - **No external dependencies**: Uses expanded entities from previous stage
   - **Configuration**: Medical modifier preferences

#### API Integration Example

For web service deployment, wrap the pipeline in a REST API:

```python
from flask import Flask, request, jsonify
from main import UMLSMedicalQueryPipeline

app = Flask(__name__)

# Initialize pipeline once at startup
pipeline = UMLSMedicalQueryPipeline(
    mrconso_path="/data/MRCONSO.RRF",
    mrrel_path="/data/MRREL.RRF",
    score_threshold=0.7
)

@app.route('/api/enhance-query', methods=['POST'])
def enhance_query():
    data = request.json
    query = data.get('query', '')
    detailed = data.get('detailed', False)
    
    try:
        result = pipeline.process_query(query, detailed_output=detailed)
        return jsonify({
            'success': True,
            'data': result
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)
```

**Request Format**:
```json
{
  "query": "patient presents with headache and fever",
  "detailed": true
}
```

**Response Format**:
```json
{
  "success": true,
  "data": {
    "input_query": "patient presents with headache and fever",
    "final_queries": [
      {
        "strategy": "original_query",
        "query": "patient presents with headache and fever"
      },
      {
        "strategy": "umls_synonym_enhancement",
        "query": "patient presents with cephalgia and pyrexia"
      },
      {
        "strategy": "umls_semantic_enrichment",
        "query": "clinical patient presents with cephalgia and pyrexia related to pain disorder"
      }
    ],
    "pipeline_info": {
      "umls_data_available": true,
      "umls_coverage": 0.85
    }
  }
}
```

### 5. Deployment Commands

#### Basic Deployment
```bash
# 1. Set up environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Test basic functionality (without UMLS data)
python main.py "patient presents with headache and fever"

# 4. Test with UMLS data
python main.py "patient presents with headache and fever" \
  --mrconso data/MRCONSO.RRF \
  --mrrel data/MRREL.RRF \
  --detailed
```

#### Production Deployment
```bash
# With full UMLS data and detailed output
python main.py "your_medical_query" \
  --mrconso /path/to/MRCONSO.RRF \
  --mrrel /path/to/MRREL.RRF \
  --export results.json \
  --detailed \
  --score-threshold 0.7
```

### 6. Performance and Resource Management

#### Memory Usage Optimization
- **UMLS files are large**: MRCONSO (~3GB), MRREL (~1GB)
- **Pandas mode**: Faster processing but higher memory usage (~2-4GB)
- **CSV mode**: Lower memory usage (~500MB-1GB) but slower processing
- **Recommendation**: Use pandas mode for production, CSV mode for constrained environments

#### Processing Speed Optimization
- **With UMLS + scispaCy**: ~2-5 seconds per query (high quality)
- **With UMLS only**: ~1-3 seconds per query (good quality)
- **Fallback mode**: ~100-200ms per query (basic quality)
- **Caching**: Implement query result caching for frequently used queries
- **Pre-loading**: Load UMLS data once at startup for better response times

#### Resource Scaling
```bash
# For high-memory environments (recommended)
export UMLS_USE_PANDAS=true

# For low-memory environments
export UMLS_USE_PANDAS=false

# Set memory limits for containers
docker run -m 4g your-umls-pipeline
```

### 7. Environment Variables (Optional)

You can set these environment variables for easier deployment:

```bash
# Set UMLS data paths
export UMLS_MRCONSO_PATH="/path/to/MRCONSO.RRF"
export UMLS_MRREL_PATH="/path/to/MRREL.RRF"

# Set default score threshold
export UMLS_SCORE_THRESHOLD="0.7"

# Control processing mode
export UMLS_USE_PANDAS="true"
```

Then modify the main script to use these if not provided via command line.

### 8. Testing Your Deployment
#### Comprehensive Testing Strategy

**1. Basic Functionality Test**
```bash
# Test fallback mode (no dependencies)
python main.py "diabetes treatment"

# Test with UMLS data
python main.py "acute chest pain" \
  --mrconso data/MRCONSO.RRF \
  --mrrel data/MRREL.RRF \
  --detailed

# Test with different score thresholds
python main.py "chronic kidney disease" \
  --mrconso data/MRCONSO.RRF \
  --mrrel data/MRREL.RRF \
  --score-threshold 0.9
```

**2. Module-Level Testing**
```bash
# Test entity linking
python entity_linker.py "patient has fever and headache"

# Test entity expansion
python entity_expand/entity_expand.py \
  --mrconso data/MRCONSO.RRF \
  --mrrel data/MRREL.RRF \
  --cui C0015967

# Test query generation
python query_generation/query_generation.py "headache and fever"
```

**3. Performance Testing**
```bash
# Time processing with different modes
time python main.py "myocardial infarction symptoms" --detailed
time python main.py "myocardial infarction symptoms" \
  --mrconso data/MRCONSO.RRF --mrrel data/MRREL.RRF --detailed
```

**4. Quality Assessment**
```bash
# Test medical terminology coverage
python main.py "acute coronary syndrome with ST elevation" \
  --mrconso data/MRCONSO.RRF --mrrel data/MRREL.RRF \
  --export test_results.json --detailed

# Review UMLS coverage in output
jq '.pipeline_info.umls_coverage' test_results.json
```

### 9. Troubleshooting

#### Common Issues and Solutions

**1. Missing UMLS Data**
- **Symptom**: "Warning: UMLS data paths not provided"
- **Solution**: System automatically falls back to pattern matching
- **Impact**: Reduced semantic enhancement quality
- **Fix**: Download UMLS data and provide file paths

**2. Missing scispaCy Dependencies**
- **Symptom**: "Warning: scispacy dependencies not available"
- **Solution**: System uses pattern-based entity extraction
- **Impact**: Reduced entity linking accuracy
- **Fix**: Install scispaCy and biomedical models

**3. Memory Issues with Large UMLS Files**
- **Symptom**: "MemoryError" or "Process killed"
- **Solution**: Switch to CSV mode instead of pandas
- **Implementation**: Set `PANDAS_AVAILABLE = False` in entity_expand.py
- **Trade-off**: Lower memory usage but slower processing

**4. Performance Issues**
- **Symptom**: Very slow query processing (>10 seconds)
- **Causes**: Large UMLS files, insufficient memory, disk I/O bottlenecks
- **Solutions**:
  - Pre-load UMLS data at startup
  - Use SSD storage for UMLS files
  - Increase available RAM
  - Implement query result caching

**5. CUI Resolution Failures**
- **Symptom**: "Unknown_C1234567" in entity expansion
- **Cause**: Missing concepts in MRCONSO data
- **Solution**: Verify UMLS data completeness and version

#### Diagnostic Commands
```bash
# Check system status
python main.py "test query" --detailed

# Verify UMLS data integrity
head -n 5 data/MRCONSO.RRF
wc -l data/MRCONSO.RRF data/MRREL.RRF

# Test individual components
python -c "import pandas; print('pandas available')"
python -c "import spacy; print('spacy available')"
python -c "import scispacy; print('scispacy available')"
```

### 10. Production Deployment

#### Container Deployment
```dockerfile
FROM python:3.9-slim

# Install system dependencies
RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Create data directory for UMLS files
RUN mkdir -p /app/data

# Set environment variables
ENV UMLS_MRCONSO_PATH=/app/data/MRCONSO.RRF
ENV UMLS_MRREL_PATH=/app/data/MRREL.RRF
ENV UMLS_USE_PANDAS=true

# Expose port for web service
EXPOSE 5000

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
  CMD python -c "from main import UMLSMedicalQueryPipeline; print('OK')"

# Default command
CMD ["python", "app.py"]  # For web service
# CMD ["python", "main.py", "--help"]  # For CLI
```

#### Docker Compose for Production
```yaml
version: '3.8'
services:
  umls-pipeline:
    build: .
    ports:
      - "5000:5000"
    volumes:
      - ./data:/app/data:ro  # Mount UMLS data
      - ./logs:/app/logs     # Mount logs
    environment:
      - UMLS_MRCONSO_PATH=/app/data/MRCONSO.RRF
      - UMLS_MRREL_PATH=/app/data/MRREL.RRF
      - UMLS_USE_PANDAS=true
    memory: 4g
    restart: unless-stopped
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:5000/health"]
      interval: 30s
      timeout: 10s
      retries: 3

  redis:  # For caching
    image: redis:alpine
    ports:
      - "6379:6379"
    restart: unless-stopped
```

#### Kubernetes Deployment
```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: umls-pipeline
spec:
  replicas: 2
  selector:
    matchLabels:
      app: umls-pipeline
  template:
    metadata:
      labels:
        app: umls-pipeline
    spec:
      containers:
      - name: umls-pipeline
        image: your-registry/umls-pipeline:latest
        ports:
        - containerPort: 5000
        env:
        - name: UMLS_MRCONSO_PATH
          value: "/data/MRCONSO.RRF"
        - name: UMLS_MRREL_PATH
          value: "/data/MRREL.RRF"
        resources:
          requests:
            memory: "2Gi"
            cpu: "500m"
          limits:
            memory: "4Gi"
            cpu: "1000m"
        volumeMounts:
        - name: umls-data
          mountPath: /data
          readOnly: true
      volumes:
      - name: umls-data
        persistentVolumeClaim:
          claimName: umls-data-pvc
```

### 11. Monitoring and Maintenance

#### Key Performance Metrics
```python
# Example monitoring integration
import time
import logging
from prometheus_client import Counter, Histogram, Gauge

# Metrics
QUERY_COUNT = Counter('umls_queries_total', 'Total number of queries processed')
QUERY_DURATION = Histogram('umls_query_duration_seconds', 'Time spent processing queries')
UMLS_COVERAGE = Gauge('umls_coverage_ratio', 'Ratio of UMLS entities to total entities')
ERROR_COUNT = Counter('umls_errors_total', 'Total number of errors', ['error_type'])

def monitor_pipeline(pipeline_func):
    def wrapper(*args, **kwargs):
        start_time = time.time()
        try:
            result = pipeline_func(*args, **kwargs)
            QUERY_COUNT.inc()
            duration = time.time() - start_time
            QUERY_DURATION.observe(duration)
            
            # Track UMLS coverage
            coverage = result.get('pipeline_info', {}).get('umls_coverage', 0)
            UMLS_COVERAGE.set(coverage)
            
            return result
        except Exception as e:
            ERROR_COUNT.labels(error_type=type(e).__name__).inc()
            raise
    return wrapper
```

#### Health Check Endpoints
```python
@app.route('/health')
def health_check():
    try:
        # Quick pipeline test
        result = pipeline.process_query("test", detailed_output=False)
        return jsonify({
            'status': 'healthy',
            'umls_available': result['pipeline_info']['umls_data_available'],
            'timestamp': datetime.utcnow().isoformat()
        })
    except Exception as e:
        return jsonify({
            'status': 'unhealthy',
            'error': str(e),
            'timestamp': datetime.utcnow().isoformat()
        }), 500

@app.route('/metrics')
def metrics():
    from prometheus_client import generate_latest
    return generate_latest()
```

#### Maintenance Tasks

**1. UMLS Data Updates**
```bash
#!/bin/bash
# update_umls.sh - Update UMLS data (run quarterly)

echo "Downloading latest UMLS data..."
wget https://download.nlm.nih.gov/umls/kss/...

echo "Backing up current data..."
cp -r /app/data /app/data_backup_$(date +%Y%m%d)

echo "Extracting new data..."
unzip umls-latest.zip
cp MRCONSO.RRF MRREL.RRF /app/data/

echo "Testing new data..."
python main.py "test query" --mrconso /app/data/MRCONSO.RRF --mrrel /app/data/MRREL.RRF

echo "Restarting services..."
docker-compose restart umls-pipeline
```

**2. Performance Monitoring**
```bash
#!/bin/bash
# monitor_performance.sh - Monitor system performance

echo "Memory usage:"
ps aux | grep python | awk '{print $6}' | awk '{sum+=$1} END {print "Total memory: " sum/1024 " MB"}

echo "Query processing times (last 100 queries):"
tail -n 100 /app/logs/pipeline.log | grep "processing time" | awk '{print $4}' | sort -n

echo "UMLS coverage (last 24h):"
grep "umls_coverage" /app/logs/pipeline.log | tail -n 1000 | awk '{sum+=$3; count++} END {print "Average coverage: " sum/count}'
```

**3. Log Rotation and Cleanup**
```bash
#!/bin/bash
# cleanup_logs.sh - Rotate and clean up logs

logrotate /etc/logrotate.d/umls-pipeline
find /app/logs -name "*.log.*" -mtime +30 -delete
find /app/exports -name "*.json" -mtime +7 -delete
```

### 12. Security Considerations

#### Data Security
- **UMLS data**: Contains medical terminology (not patient data) but still requires secure handling
- **Query logging**: Be cautious about logging potentially sensitive medical queries
- **Access controls**: Implement proper authentication and authorization for API endpoints
- **Network security**: Use HTTPS for all API communications

#### Input Validation and Sanitization
```python
# Example input validation
import re
from flask import request, jsonify

def validate_query(query):
    if not query or len(query.strip()) == 0:
        return False, "Query cannot be empty"
    
    if len(query) > 1000:
        return False, "Query too long (max 1000 characters)"
    
    # Check for potential injection patterns
    dangerous_patterns = [r'<script', r'javascript:', r'data:', r'vbscript:']
    query_lower = query.lower()
    for pattern in dangerous_patterns:
        if re.search(pattern, query_lower):
            return False, "Invalid characters detected"
    
    return True, "Valid"

@app.route('/api/enhance-query', methods=['POST'])
def enhance_query():
    data = request.json
    query = data.get('query', '')
    
    # Validate input
    valid, message = validate_query(query)
    if not valid:
        return jsonify({'error': message}), 400
    
    # Process query...
```

#### Rate Limiting
```python
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

limiter = Limiter(
    app,
    key_func=get_remote_address,
    default_limits=["200 per day", "50 per hour"]
)

@app.route('/api/enhance-query', methods=['POST'])
@limiter.limit("10 per minute")
def enhance_query():
    # Process query...
```

---

## Quick Start Checklist

- [ ] Python 3.8+ installed
- [ ] Virtual environment created and activated
- [ ] Dependencies installed (`pip install -r requirements.txt`)
- [ ] UMLS account registered (if using UMLS data)
- [ ] MRCONSO.RRF and MRREL.RRF downloaded (if using UMLS data)
- [ ] Data directory created and files placed
- [ ] Basic test completed (`python main.py "test query"`)
- [ ] Full test with UMLS data completed (if applicable)
- [ ] Performance testing completed
- [ ] Production deployment configured
- [ ] Monitoring and health checks implemented
- [ ] Security measures implemented

## Support and Troubleshooting

For issues or questions:
1. Check the troubleshooting section above
2. Test individual modules to isolate issues
3. Verify UMLS data paths and format
4. Check dependency versions and compatibility
5. Review system logs for detailed error information

## Version History

- **v1.0**: Initial release with basic UMLS integration
- **v1.1**: Added graceful degradation and fallback modes
- **v1.2**: Enhanced entity expansion with semantic relations
- **v1.3**: Improved query generation strategies
- **Current**: Production-ready deployment with comprehensive monitoring