# Website Scraper

A Python web scraper for nonprofit capacity building organization analysis. Crawls websites, searches for keywords related to nonprofit capacity building, and exports structured results to CSV, text, and Excel formats.

## Features

- **Smart crawling** — respects `robots.txt`, stays within domain, prioritizes relevant pages
- **Keyword analysis** — searches for 100+ nonprofit capacity building keywords (customizable)
- **Criteria evaluation** — analyzes pricing models, impact tracking, modalities, peer coaching, and cultural relevance
- **Duplicate detection** — avoids repeat content with text similarity comparison
- **Multiple exports** — CSV, detailed text reports, and multi-sheet Excel workbooks

## Requirements

- Python 3.8+
- `requests`
- `beautifulsoup4`
- `pandas` (for Excel export)
- `xlsxwriter` (for Excel export)

## Usage

```python
from scraper import NonprofitCapacityBuildingScraper

scraper = NonprofitCapacityBuildingScraper(
    start_url="https://example.org",
    delay=1.0,
    max_pages=300
)

results = scraper.crawl()
scraper.export_results_to_csv(results)
scraper.export_results_to_file(results)
```

## License

[MIT](LICENSE)
