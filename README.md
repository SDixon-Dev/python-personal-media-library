# Personal Media Library Manager (Python)

A Python-based personal media management system designed to catalogue and manage a physical film collection using **Obsidian**, **TMDB** and **OMDb**.

The project automates the process of creating structured film records by searching online movie databases, retrieving film metadata, downloading poster artwork and generating organised Markdown notes within an Obsidian vault.

The system has been developed iteratively from a basic film importer into a more comprehensive collection management tool capable of creating, updating and maintaining records for physical Blu-ray and DVD editions.

---

## Overview

The Personal Media Library Manager was created to replace a manually maintained spreadsheet-based film collection with a more flexible and automated system.

Rather than manually entering information for every film, the Python importer allows the user to search for a film by title and select the correct result.

The application then retrieves information including:

- Film title
- Release year
- Runtime
- Genres
- TMDB rating
- IMDb rating
- Rotten Tomatoes score
- BBFC classification
- Poster artwork
- Cast
- Directors
- Writers
- Directors of Photography
- Producers
- Editors
- Composers

Collection-specific information can then be added separately, including:

- Physical format
- Edition
- Film cut
- Edition runtime
- BBFC classification
- Storage location
- Audio information
- Edition-specific notes

The resulting metadata is stored as structured YAML within Markdown film notes that can be viewed and filtered through **Obsidian Bases**.

---

## Technologies Used

- Python 3
- Obsidian
- Obsidian Bases
- TMDB API
- OMDb API
- Requests
- python-dotenv
- PyYAML
- pathlib
- JSON
- YAML
- Markdown
- Git
- GitHub

---

# Project Structure

The application is separated into several Python modules, each responsible for a different part of the system.

## `main.py`

Acts as the main entry point for the application.

It controls the overall workflow including:

- Searching for films
- Displaying search results
- Allowing the user to select a film
- Retrieving metadata
- Displaying film information
- Checking whether a film already exists
- Creating new records
- Updating existing records
- Managing collection-specific information
- Managing physical editions
- Confirming changes before saving

---

## `tmdb_client.py`

Handles communication with **The Movie Database (TMDB)**.

It is responsible for retrieving information such as:

- Film search results
- Film details
- Release dates
- Runtime
- Genres
- Cast
- Crew
- External IDs
- Poster paths

TMDB provides the primary source of film metadata used by the importer.

---

## `omdb_client.py`

Handles communication with the **OMDb API**.

OMDb supplements the TMDB information with additional ratings and identifiers, including:

- IMDb ratings
- Rotten Tomatoes scores
- IMDb identifiers

This allows metadata from multiple sources to be combined into a single film record.

---

## `obsidian_manager.py`

Handles interaction between the Python importer and the Obsidian film library.

Responsibilities include:

- Creating Markdown film notes
- Reading existing film notes
- Updating existing notes
- Parsing YAML frontmatter
- Writing YAML metadata
- Creating safe Windows filenames
- Matching existing film records
- Normalising film titles
- Migrating older metadata structures
- Managing physical editions
- Preventing incorrect film matches

This module allows the film database to evolve without requiring every existing note to be manually recreated.

---

## `.env`

Stores environment-specific configuration and API credentials.

Examples include:

- TMDB API credentials
- OMDb API credentials
- Obsidian film folder location
- Poster storage location

Sensitive API credentials should not be committed to GitHub.

---

# Film Import Workflow

The program follows a structured workflow when adding a film.

### 1. Search

The user enters a film title.

The program searches TMDB and displays matching films along with their release years.

### 2. Selection

The user selects the correct film from the search results.

This helps distinguish remakes, sequels and films with similar titles.

### 3. Metadata Retrieval

The program retrieves the selected film's metadata from TMDB and OMDb.

### 4. Poster Download

Poster artwork is downloaded and stored within the Obsidian library's assets directory.

### 5. Existing Record Check

The program checks whether the selected film already exists in the Obsidian library.

TMDB IDs are used as the primary identifier where available.

Title and release year provide a fallback matching mechanism.

### 6. Collection Information

The user can enter information relating specifically to their physical copy of the film.

### 7. Preview

Changes are displayed before the film note is written.

### 8. Save

The user confirms the operation and the Markdown film record is created or updated.

---

# Film Metadata

Each film is stored as a Markdown document containing YAML frontmatter.

A simplified record may contain:

```yaml
title: Alien
year: 1979

genres:
  - Horror
  - Science Fiction

ratings:
  imdb: 8.5
  rotten_tomatoes: 93
  letterboxd:
  tmdb: 8.2

watched: false

ids:
  tmdb: 348
  imdb: tt0078748
```

The structured metadata allows Obsidian to treat the collection similarly to a database.

---

# Physical Edition Management

A film can contain information about one or more physical copies.

For example:

```yaml
editions:
  - format: Blu-ray
    edition_name: Standard Edition
    cuts:
      - Theatrical Edition
    runtime: 117
    bbfc: 15
    location: Blu-ray Collection
```

This allows the system to represent situations where the same film is owned:

- On multiple formats
- In different editions
- With theatrical and extended cuts
- With different runtimes
- With different audio configurations

---

# Multiple Versions of the Same Film

Films can share identical titles despite being completely different productions.

For example:

```text
Planet of the Apes (1968)
Planet of the Apes (2001)
```

Earlier versions of the importer primarily relied on title matching.

The matching system was improved to use:

1. TMDB ID as the primary identifier
2. Title and year as a fallback

This prevents remakes and films sharing the same title from incorrectly updating each other's records.

Filename collision handling can additionally distinguish records using release years where necessary.

---

# Title Normalisation

Film titles can contain unusual punctuation and Unicode characters.

For example:

```text
Alien³
```

Title normalisation was introduced so that these characters can be handled consistently when comparing records without incorrectly treating separate films as identical.

The system also normalises whitespace and filename formatting.

---

# Safe Filename Generation

Film titles may contain characters that cannot safely be used in Windows filenames.

The importer automatically converts invalid characters when generating Markdown filenames.

For example, punctuation such as a colon can be replaced with a hyphen.

Whitespace around generated hyphens is also standardised so filenames remain consistent.

Example:

```text
The Lord of the Rings: The Two Towers
```

can become:

```text
The Lord of the Rings - The Two Towers.md
```

rather than producing inconsistent variants such as:

```text
The Lord of the Rings- The Two Towers.md
```

---

# Obsidian Film Catalogue

The generated film notes are displayed using **Obsidian Bases**.

This creates database-style views over the underlying Markdown files.

The main catalogue can display properties such as:

| Property | Description |
|---|---|
| Title | Film title |
| Year | Release year |
| Genres | Film genres |
| Runtime | Runtime in minutes |
| BBFC | UK classification |
| IMDb | IMDb rating |
| Rotten Tomatoes | Rotten Tomatoes score |
| Letterboxd | Letterboxd rating |
| TMDB | TMDB rating |
| Watched | Whether the film has been watched |

---

## Sort Title

A calculated **Sort Title** property is used so leading articles do not distort alphabetical sorting.

For example:

```text
The Batman
```

can be sorted under:

```text
Batman
```

rather than every title beginning with `The` appearing together.

The same approach can account for leading articles such as:

- The
- A
- An

while the actual film title remains unchanged.

---

# Catalogue Views

Several Obsidian Base views have been created to make the collection easier to browse.

## All Films

Displays the complete film collection.

## Watched

Displays films marked as watched.

## Unwatched

Displays films that have not yet been marked as watched.

## Blu-ray

Displays films with a Blu-ray physical edition.

## DVD

Displays films with a DVD physical edition.

## Posters

Provides a visual card-based representation of the film collection.

Each card can display the film poster alongside selected metadata such as:

- Title
- Year
- TMDB rating
- BBFC classification

Selecting a card opens the complete film note.

---

# Development Iterations

The project has gone through several development stages as the requirements of the collection became more complex.

## Version 1 — Basic Film Importer

The initial version focused on searching TMDB and retrieving basic film information.

---

## Version 2 — Obsidian Integration

The importer was expanded to generate Markdown records within an Obsidian vault.

---

## Version 3 — Poster Integration

TMDB poster artwork was added to the import process.


---

## Version 4 — Cast and Crew Metadata

TMDB credits were integrated to provide more detailed production information.

---

## Version 5 — Existing Film Updates

The application was expanded from simply creating films to maintaining existing records.

---

## Version 6 — Physical Collection Management

Collection-specific metadata was separated from general film metadata.
Multiple physical editions can be associated with the same film.

---

## Version 7 — Edition Editing and Deletion

Physical-edition management was expanded so existing records can be maintained rather than only appended.

---

## Version 8 — Improved Film Matching

Testing identified problems with films containing unusual characters and films sharing similar or identical names.

Examples used during development included:

```text
Alien
Alien³
```

and:

```text
Planet of the Apes (1968)
Planet of the Apes (2001)
```

---

## Version 9 — Obsidian Catalogue

Obsidian Bases were introduced to provide a graphical database interface over the Markdown records.
Calculated properties were also introduced for information stored within nested YAML structures.

---

# Testing and Debugging

The application has been tested incrementally throughout development.

Testing has included both expected workflows and edge cases discovered while importing the real physical film collection.

---

## Existing Record Testing

Films were repeatedly imported to verify that the system updates an existing record instead of creating unnecessary duplicates.

---

## Metadata Migration Testing

Older records were tested against newer versions of the schema.

A metadata migration process was introduced so older records can be upgraded to the current structure.

---

## Physical Edition Testing

Physical edition management was tested by:

- Adding editions
- Editing editions
- Adding multiple formats
- Removing editions
- Testing duplicate entries

An accidental duplicate Blu-ray edition provided a practical test case for the edition deletion functionality.

---

## Unicode Title Testing

`Alien³` exposed a title-matching edge case.

The system originally risked treating:

```text
Alien
```

and:

```text
Alien³
```

as equivalent.

The title normalisation and matching logic was revised to prevent this behaviour.

---

## Duplicate Film Title Testing

The collection contains both the 1968 and 2001 versions of:

```text
Planet of the Apes
```

This exposed the limitation of using titles alone as film identifiers.

TMDB ID matching and title/year fallback logic were introduced to distinguish different films with identical titles.

---

## Filename Testing

Film titles containing punctuation were tested to ensure generated filenames remain valid on Windows.

Filename formatting was also improved to provide consistent spacing around replacement hyphens.

---

## Real Collection Testing

Rather than testing solely with sample records, the importer has been used to populate the actual Blu-ray collection.

This provides a larger and more varied dataset for identifying:

- Duplicate titles
- Unusual punctuation
- Missing metadata
- Multiple editions
- Different classifications
- Different cuts
- Metadata inconsistencies

---

# Running the Project

## 1. Requirements

Ensure Python 3 is installed.

Install the required packages:

```bash
python -m pip install requests python-dotenv pyyaml
```

---

## 2. Configure Environment Variables

Create a `.env` file containing the required API credentials and directory configuration.

## 3. Configure the Obsidian Vault

The project expects an Obsidian structure containing locations for film notes and poster artwork.

For example:

```text
Home Film Library/
│
├── Assets & Posters/
│
├── Dashboards/
│   └── Film Catalogue
│
├── Films/
│
└── Templates/
    └── Movie Template
```

---

## 4. Run the Importer

From the project directory:

```bash
python main.py
```

The application will then prompt for a film search.

---

# Future Improvements

## Continuous Import Workflow

Allow the user to search for another film immediately after creating or updating a record rather than requiring the Python program to be restarted.

The workflow could become:

```text
Search
  ↓
Select Film
  ↓
Create / Update
  ↓
Search for another film?
  ↓
Yes → Search again
No  → Exit
```

---

## Automatic Filename Collision Management

Automatically detect films sharing the same title and append the release year when necessary.

For example:

```text
Planet of the Apes (1968).md
Planet of the Apes (2001).md
```

---

## Additional Ratings

Expand rating support to include additional sources such as Letterboxd where technically and legally appropriate.

---

## Improved Edition Management

Allow more detailed physical media information including:

- Disc count
- Steelbook editions
- Collector's editions
- 4K UHD
- Box sets
- Region codes
- HDR format
- Dolby Vision
- Audio codecs
- Commentary tracks
- Special features

---

## Collection Statistics

Generate statistics such as:

- Total films
- Total Blu-rays
- Total DVDs
- Watched percentage
- Unwatched percentage
- Films by decade
- Films by genre
- Average runtime
- Average rating
- BBFC distribution

---

## Dashboard Visualisations

Create charts and summaries showing the composition of the collection.

Potential visualisations include:

- Films by decade
- Films by genre
- Films by format
- Ratings distribution
- Runtime distribution
- Watched vs unwatched

---

## Search and Filtering Improvements

Create additional Obsidian views for:

- Genre
- Decade
- BBFC classification
- Director
- Runtime
- Rating
- Physical format
- Collection location

---

## Graphical User Interface

Replace or supplement the command-line interface with a graphical application.

A future GUI could provide:

- Search bar
- Search result posters
- Film previews
- Metadata editing
- Physical edition management
- Collection browsing
- Filters
- Poster grids
- Statistics

---

## Standalone Application

A longer-term development goal is to move beyond Obsidian and create a dedicated personal media library application.

The existing Python importer and structured metadata could provide the foundation for:

```text
Current System
Python + APIs + Obsidian
        ↓
Desktop/Web Interface
        ↓
Dedicated Media Library Manager
```

This would retain the automated metadata collection developed in the current project while providing a purpose-built user interface.

---

## Automated Testing

Introduce a formal automated test suite for functions such as:

- Title normalisation
- Filename generation
- Duplicate detection
- Metadata migration
- YAML parsing
- Film matching
- Edition creation
- Edition deletion

Tests should include edge cases such as:

```text
Alien
Alien³
Planet of the Apes (1968)
Planet of the Apes (2001)
'71
The Lord of the Rings: The Two Towers
```

---

## Error Handling

Improve handling of:

- API connection failures
- Missing API results
- Invalid user input
- Missing poster artwork
- Malformed YAML
- Missing environment variables
- File permission errors
- Interrupted downloads

---

## Backup and Recovery

Introduce automatic backups before modifying existing film notes.

This would provide additional protection against accidental data loss when updating the collection.

---

# Skills Demonstrated

This project demonstrates practical experience with:

- Python programming
- Modular application design
- Functions
- Loops and conditional logic
- Dictionaries and lists
- File handling
- pathlib
- JSON
- YAML
- Markdown
- REST APIs
- API authentication
- HTTP requests
- Environment variables
- Data parsing
- Data transformation
- Unicode handling
- String normalisation
- Filename sanitisation
- Duplicate detection
- Unique identifiers
- Data migration
- CRUD-style operations
- Metadata management
- Input validation
- Error handling
- Obsidian
- Obsidian Bases
- Database-style filtering
- Calculated properties
- Testing
- Debugging
- Refactoring
- Edge-case analysis
- Git
- GitHub

---

# Learning Outcomes

Through developing and expanding this project I developed a stronger understanding of:

- Designing a Python application across multiple modules rather than a single script.
- Integrating external REST APIs into a Python application.
- Combining information retrieved from multiple data sources.
- Managing API credentials securely using environment variables.
- Representing structured information using YAML.
- Programmatically creating and updating Markdown documents.
- Designing metadata structures that can evolve as project requirements change.
- Migrating older data when a schema is updated.
- Separating general film metadata from information relating to individual physical copies.
- Using unique identifiers rather than names alone to identify records reliably.
- Handling films with identical or unusual titles.
- Working with Unicode characters and filename restrictions.
- Designing safeguards before modifying existing data.
- Building interactive command-line workflows.
- Using real collection data to uncover edge cases that small test datasets may not expose.
- Creating database-style interfaces over structured Markdown data with Obsidian Bases.
- Developing filtered and visual views over the same underlying dataset.
- Refactoring working code as requirements become more complex.
- Identifying opportunities to evolve a prototype into a larger standalone application.

---

## Current Project Status

The core film importing and collection management system is functional.

The current implementation supports:

- Film searching
- Metadata retrieval
- Poster downloading
- Film note creation
- Existing film updates
- Cast and crew metadata
- Ratings
- Physical edition management
- Edition editing and deletion
- Duplicate-title handling
- Obsidian catalogue views
- Poster browsing
- Blu-ray collection management

The Blu-ray collection has been populated using the importer and is being used as the main real-world dataset for continued development and testing.

---

## Author

**Sean Dixon**
