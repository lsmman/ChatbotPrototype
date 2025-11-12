# COSWORD - 실무 용어집 학습 챗봇

## Overview

COSWORD is a Korean terminology learning chatbot that provides search and lookup functionality for business/technical terms. The application reads Excel files containing term definitions and provides an interactive interface for users to search and learn terminology through a Gradio-based web interface.

The system normalizes search queries to handle variations in spacing, capitalization, and special characters, making it resilient to different input formats. It supports multiple Excel sheets and categorizes terms for organized browsing.

## User Preferences

Preferred communication style: Simple, everyday language.

## System Architecture

### Frontend Architecture
- **UI Framework**: Gradio (web-based interface)
- **User Interaction**: Simple search-based interface for term lookup
- **Display**: Preserves original formatting of term definitions including line breaks and special characters

### Backend Architecture
- **Language**: Python 3
- **Core Pattern**: Dictionary-based in-memory indexing
- **Search Strategy**: Normalized key matching with fuzzy search capabilities using `difflib`
  - Rationale: Provides tolerance for user input variations while maintaining fast lookups
  - Handles spacing, capitalization, and special character variations
  
### Data Processing
- **Normalization Pipeline**: 
  - Unicode normalization (NFKC)
  - Case folding (lowercase)
  - Removal of whitespace, hyphens, underscores, slashes, and special punctuation
  - Rationale: Ensures "Air Cloud", "air-cloud", and "AIRCLOUD" all match the same entry
  
- **Korean Language Support**:
  - Initial consonant (초성) grouping system for Korean terms
  - Unicode normalization for consistent Korean character handling

- **Data Structure**:
  ```python
  term_index = {
    "normalized_key": [
      {
        "term": "Original Term Display",
        "desc": "Original description with formatting",
        "cat": "Category name"
      }
    ]
  }
  ```
  - Rationale: Allows multiple definitions for the same term while preserving original formatting

### Excel Data Import
- **Library**: pandas + openpyxl
- **Strategy**: Multi-sheet scanning without header assumptions
- **Data Preservation**: Original text formatting and line breaks maintained
- **Rationale**: Business terminology often comes from various sources with inconsistent formatting; this approach maximizes compatibility

## External Dependencies

### Python Libraries
- **pandas**: Excel file parsing and data manipulation
- **openpyxl**: Excel file format support (.xlsx)
- **gradio**: Web UI framework (version 4.44.0 specified in attached assets)
- **difflib**: Fuzzy string matching for search suggestions
- **unicodedata**: Unicode normalization for text processing

### Data Sources
- Excel files (.xlsx format) containing terminology data
- Expected structure: Terms and definitions across multiple sheets
- No strict schema enforcement - flexible column detection

### File System
- In-memory data storage (no persistent database)
- Excel files uploaded at runtime (Colab environment support detected)
- Application state maintained in global variables during session