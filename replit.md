# COSWORD - 실무 용어집 학습 챗봇

## Overview

COSWORD is a Korean terminology learning chatbot that provides search and lookup functionality for business/technical terms. The application uses Gradio for the web interface and PostgreSQL for storing user feedback. The app features dark/light mode theming, localStorage-based bookmarks, job category browsing, and an admin dashboard for managing feedback and uploading new terminology data.

The system normalizes search queries to handle variations in spacing, capitalization, and special characters, making it resilient to different input formats. It supports multiple Excel sheets and categorizes terms for organized browsing.

## Recent Changes (November 12, 2025)

- **Admin Dashboard Integration**: Consolidated admin functionality into main app.py with modal-based UI
  - Password-protected admin login (via ADMIN_PASSWORD environment variable)
  - Feedback analytics and viewing
  - Supplement management (user-suggested term improvements)
  - Excel upload with duplicate detection and merging
  - Fixed critical bug: DataFrame operations now preserve Korean column names (용어, 설명, 분류)

- **UI/UX Improvements**:
  - Modal-based admin interface (opens on button click, closes with backdrop)
  - Dark mode by default (#000000 background), light mode toggle (🌙/☀️)
  - localStorage-based bookmark system with star icons
  - Category cards for job function browsing (9 categories)
  - Alphabet navigation for Korean initial consonants (초성)

- **Architecture**:
  - Single-file consolidation: All logic in app.py (removed admin.py, shared_data.py)
  - PostgreSQL integration for feedback storage
  - GitHub integration for version control

## User Preferences

- Preferred communication style: Simple, everyday language
- Design preferences: Red brand color (#EF4444), modal-based admin UI
- Technical preferences: Gradio (not Streamlit), localStorage for client-side data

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