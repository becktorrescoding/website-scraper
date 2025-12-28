import csv
import datetime
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse, urlunparse
from urllib.robotparser import RobotFileParser
import time
from collections import defaultdict, Counter
from typing import Set, List, Dict
import logging

class NonprofitCapacityBuildingScraper:
    def __init__(self, start_url: str, keywords: List[str] = None, delay: float = 1.0, max_pages: int = 100):
        """
        Initialize the nonprofit capacity building website scraper

        Args:
            start_url: Any URL from the website you want to scrape (will extract base domain)
            keywords: List of keywords to search for (uses nonprofit-focused defaults if None)
            delay: Delay between requests in seconds (be respectful!)
            max_pages: Maximum number of pages to scrape
        """
        self.start_url = start_url

        # Default nonprofit capacity building keywords if none provided
        if keywords is None:
            keywords = self.get_default_nonprofit_keywords()

        self.keywords = [kw.lower() for kw in keywords]  # Convert to lowercase for case-insensitive search
        self.delay = delay
        self.max_pages = max_pages

        # Parse the provided URL to get domain info
        self.parsed_url = urlparse(start_url)
        self.domain = f"{self.parsed_url.scheme}://{self.parsed_url.netloc}"

        # Extract base URL (domain root) and add common starting points
        self.base_url = self.domain

        # Track visited URLs and results
        self.visited_urls: Set[str] = set()
        # Start with both the provided URL and the domain root
        self.to_visit: List[str] = [self.base_url, start_url]
        self.results: Dict[str, Dict] = defaultdict(lambda: {'count': 0, 'contexts': [], 'page_title': '', 'page_summary': ''})

        # Track nonprofit-specific metrics
        self.nonprofit_indicators = {
            'services_found': 0,
            'programs_found': 0,
            'impact_metrics': 0,
            'capacity_building_mentions': 0
        }

        # Setup session with headers
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        })

        # Setup logging
        logging.basicConfig(level=logging.INFO)
        self.logger = logging.getLogger(__name__)

        # Check robots.txt
        self.check_robots_txt()

        self.logger.info(f"Initialized nonprofit capacity building scraper for domain: {self.domain}")
        self.logger.info(f"Starting URL: {self.start_url}")
        self.logger.info(f"Will crawl entire site focusing on nonprofit capacity building content")

    def get_default_nonprofit_keywords(self) -> List[str]:
        """Return default keywords focused on nonprofit capacity building"""
        return [
            # Core capacity building terms
            "capacity building", "organizational development", "nonprofit training",
            "leadership development", "board development", "strategic planning",
            "program evaluation", "outcome measurement", "impact assessment",

            # Service delivery terms
            "consulting services", "technical assistance", "coaching", "mentoring",
            "workshop", "training program", "professional development",
            "organizational assessment", "needs assessment",

            # Target audiences
            "nonprofit organizations", "501c3", "charitable organizations",
            "community-based organizations", "social sector", "civil society",
            "mission-driven", "social impact", "community development",

            # Specific focus areas
            "fundraising", "grant writing", "donor development", "financial management",
            "program management", "volunteer management", "board governance",
            "diversity equity inclusion", "DEI", "racial equity", "social justice",

            # Evidence and outcomes
            "case study", "success story", "testimonial", "impact report",
            "evaluation results", "outcomes achieved", "effectiveness",
            "evidence-based", "best practices", "lessons learned",

            # Delivery methods
            "online training", "virtual workshops", "remote coaching",
            "in-person training", "blended learning", "peer learning",
            "cohort model", "learning community",

            # Organizational types
            "small nonprofit", "emerging nonprofit", "grassroots organization",
            "community organization", "faith-based", "minority-led",
            "women-led", "youth-serving", "arts organization",

            # Funding and sustainability
            "sustainability", "revenue diversification", "earned income",
            "social enterprise", "partnership development", "collaboration",
            "funder relations", "proposal writing", "budget management",

            # Pricing
            "cost of services", "pricing", "fee structure", "sliding scale",
            "per person cost", "per organization cost", "membership fee", "subscription",
            "consulting fee", "training cost"
        ]

    def check_robots_txt(self):
        """Check robots.txt to see if we're allowed to scrape"""
        try:
            robots_url = urljoin(self.domain, '/robots.txt')
            rp = RobotFileParser()
            rp.set_url(robots_url)
            rp.read()

            if not rp.can_fetch('*', self.start_url):
                self.logger.warning(f"robots.txt disallows scraping {self.start_url}")
            else:
                self.logger.info("robots.txt allows scraping")

        except Exception as e:
            self.logger.warning(f"Could not check robots.txt: {e}")

    def is_valid_url(self, url: str) -> bool:
        """Check if URL is valid and within the same domain"""
        try:
            parsed = urlparse(url)

            # Must be same domain
            if parsed.netloc != self.parsed_url.netloc:
                return False

            # Skip common non-content files
            skip_extensions = {'.pdf', '.jpg', '.jpeg', '.png', '.gif', '.css', '.js', '.zip', '.exe'}
            if any(url.lower().endswith(ext) for ext in skip_extensions):
                return False

            # Skip common non-content paths
            skip_paths = {'/admin', '/login', '/logout', '/api/', '/ajax/'}
            if any(skip_path in url.lower() for skip_path in skip_paths):
                return False

            return True

        except Exception:
            return False

    def extract_links(self, soup: BeautifulSoup, current_url: str) -> List[str]:
        """Extract all valid links from the page, prioritizing nonprofit-relevant pages"""
        links = []
        priority_links = []

        # Keywords that indicate high-value nonprofit pages
        priority_keywords = [
            'services', 'programs', 'training', 'consulting', 'about',
            'impact', 'results', 'case-studies', 'testimonials',
            'approach', 'methodology', 'team', 'expertise'
        ]

        for link in soup.find_all('a', href=True):
            href = link['href']

            # Convert relative URLs to absolute
            absolute_url = urljoin(current_url, href)

            # Remove fragments and query parameters for deduplication
            parsed = urlparse(absolute_url)
            clean_url = urlunparse((parsed.scheme, parsed.netloc, parsed.path, '', '', ''))

            if self.is_valid_url(clean_url) and clean_url not in self.visited_urls:
                # Check if this is a priority link
                is_priority = any(keyword in clean_url.lower() or
                                  keyword in link.get_text().lower()
                                  for keyword in priority_keywords)

                if is_priority:
                    priority_links.append(clean_url)
                else:
                    links.append(clean_url)

        # Return priority links first
        return priority_links + links

    def analyze_nonprofit_indicators(self, soup: BeautifulSoup, url: str):
        """Analyze the page for nonprofit-specific indicators"""
        text = soup.get_text().lower()

        # Count service-related mentions
        service_terms = ['service', 'program', 'offering', 'solution']
        for term in service_terms:
            if term in text:
                self.nonprofit_indicators['services_found'] += text.count(term)

        # Count capacity building specific mentions
        capacity_terms = ['capacity building', 'organizational development', 'training', 'coaching']
        for term in capacity_terms:
            if term in text:
                self.nonprofit_indicators['capacity_building_mentions'] += text.count(term)

        # Look for impact metrics
        impact_indicators = ['impact', 'outcome', 'result', 'effectiveness', 'evaluation']
        for indicator in impact_indicators:
            if indicator in text:
                self.nonprofit_indicators['impact_metrics'] += text.count(indicator)

    def generate_page_summary(self, soup: BeautifulSoup, url: str, found_keywords: List[str]) -> str:
        """Generate a concise summary of the page content focused on nonprofit capacity building"""

        # Extract page title
        title = soup.find('title')
        page_title = title.get_text().strip() if title else "No title"

        # Get main headings
        headings = []
        for h_tag in soup.find_all(['h1', 'h2', 'h3']):
            heading_text = h_tag.get_text().strip()
            if heading_text and len(heading_text) > 3:
                headings.append(heading_text)

        # Extract key sentences that contain our keywords
        key_sentences = []
        all_text = soup.get_text()
        sentences = [s.strip() for s in all_text.replace('\n', ' ').split('.') if len(s.strip()) > 20]

        for sentence in sentences[:50]:  # Limit to first 50 sentences for performance
            sentence_lower = sentence.lower()
            if any(keyword in sentence_lower for keyword in found_keywords):
                if len(sentence) < 200:  # Avoid overly long sentences
                    key_sentences.append(sentence.strip())
                if len(key_sentences) >= 3:  # Limit to 3 key sentences
                    break

        # Build summary
        summary_parts = [f"Page: {page_title}"]

        if headings:
            summary_parts.append(f"Main sections: {', '.join(headings[:3])}")

        if found_keywords:
            keyword_counts = Counter()
            full_text_lower = all_text.lower()
            for keyword in found_keywords:
                keyword_counts[keyword] = full_text_lower.count(keyword.lower())

            top_keywords = [f"{kw} ({count})" for kw, count in keyword_counts.most_common(5)]
            summary_parts.append(f"Key topics: {', '.join(top_keywords)}")

        if key_sentences:
            summary_parts.append(f"Key content: {' | '.join(key_sentences[:2])}")

        return " • ".join(summary_parts)

    def calculate_text_similarity(self, text1: str, text2: str) -> float:
        """Calculate similarity between two texts based on word overlap"""
        words1 = set(text1.lower().split())
        words2 = set(text2.lower().split())

        if not words1 or not words2:
            return 0.0

        intersection = words1.intersection(words2)
        union = words1.union(words2)

        return len(intersection) / len(union) if union else 0.0

    def is_duplicate_content(self, new_text: str, existing_contexts: List[str], threshold: float = 0.8) -> bool:
        """Check if new text is too similar to existing contexts"""
        for existing_text in existing_contexts:
            similarity = self.calculate_text_similarity(new_text, existing_text)
            if similarity >= threshold:
                return True
        return False

    def search_keywords_in_text(self, text: str, url: str, soup: BeautifulSoup):
        """Search for keywords in the text and store results with full paragraph context, avoiding duplicates"""
        text_lower = text.lower()

        # Track which keywords are found in each paragraph to avoid duplicates
        found_paragraphs = []
        found_keywords_on_page = []

        for keyword in self.keywords:
            if keyword in text_lower:
                found_keywords_on_page.append(keyword)
                # Find paragraphs containing the keyword
                paragraphs = soup.find_all(['p', 'div', 'section', 'article', 'li', 'td', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6'])

                for para in paragraphs:
                    para_text = para.get_text().strip()
                    if para_text and keyword.lower() in para_text.lower():
                        # Clean up the paragraph text
                        clean_paragraph = ' '.join(para_text.split())  # Remove extra whitespace

                        # Only add if it's substantial (more than just the keyword)
                        if len(clean_paragraph) > len(keyword) + 10:
                            # Check for duplicates across all results globally
                            all_existing_contexts = []
                            for url_data in self.results.values():
                                all_existing_contexts.extend([ctx['text'] for ctx in url_data['contexts']])

                            # Also check against paragraphs already found in this page
                            current_page_contexts = [ctx['text'] for ctx in found_paragraphs]
                            all_contexts_to_check = all_existing_contexts + current_page_contexts

                            # Only add if not duplicate (less than 80% similarity)
                            if not self.is_duplicate_content(clean_paragraph, all_contexts_to_check, threshold=0.8):
                                # Find all keywords in this paragraph
                                keywords_in_paragraph = []
                                for kw in self.keywords:
                                    if kw.lower() in clean_paragraph.lower():
                                        keywords_in_paragraph.append(kw)

                                paragraph_data = {
                                    'text': clean_paragraph,
                                    'keywords': keywords_in_paragraph,
                                    'primary_keyword': keyword  # The keyword that initially found this paragraph
                                }

                                found_paragraphs.append(paragraph_data)

        # Generate page summary if keywords were found
        if found_keywords_on_page:
            page_title = soup.find('title')
            self.results[url]['page_title'] = page_title.get_text().strip() if page_title else "No title"
            self.results[url]['page_summary'] = self.generate_page_summary(soup, url, found_keywords_on_page)

        # Add all unique paragraphs found on this page to results
        for para_data in found_paragraphs:
            self.results[url]['contexts'].append(para_data)
            # Count all keyword occurrences in this paragraph
            for kw in para_data['keywords']:
                self.results[url]['count'] += para_data['text'].lower().count(kw.lower())

    def scrape_page(self, url: str) -> bool:
        """Scrape a single page and return success status"""
        try:
            self.logger.info(f"Scraping: {url}")

            response = self.session.get(url, timeout=10)
            response.raise_for_status()

            # Only process HTML content
            content_type = response.headers.get('content-type', '').lower()
            if 'text/html' not in content_type:
                return False

            soup = BeautifulSoup(response.content, 'html.parser')

            # Remove script and style elements
            for script in soup(["script", "style"]):
                script.decompose()

            # Extract text content
            text = soup.get_text()

            # Analyze nonprofit indicators
            self.analyze_nonprofit_indicators(soup, url)

            # Search for keywords (now passing soup for paragraph extraction)
            self.search_keywords_in_text(text, url, soup)

            # Extract new links to visit
            new_links = self.extract_links(soup, url)
            for link in new_links:
                if link not in self.to_visit:
                    self.to_visit.append(link)

            return True

        except requests.exceptions.RequestException as e:
            self.logger.error(f"Error scraping {url}: {e}")
            return False
        except Exception as e:
            self.logger.error(f"Unexpected error scraping {url}: {e}")
            return False

    def crawl(self):
        """Main crawling method"""
        self.logger.info(f"Starting nonprofit capacity building crawl of {self.domain}")
        self.logger.info(f"Initial URL: {self.start_url}")
        self.logger.info(f"Searching for {len(self.keywords)} nonprofit-focused keywords")
        self.logger.info(f"Will crawl up to {self.max_pages} pages")

        pages_scraped = 0

        while self.to_visit and pages_scraped < self.max_pages:
            url = self.to_visit.pop(0)

            if url in self.visited_urls:
                continue

            self.visited_urls.add(url)

            if self.scrape_page(url):
                pages_scraped += 1

                # Log progress every 10 pages
                if pages_scraped % 10 == 0:
                    self.logger.info(f"Progress: {pages_scraped}/{self.max_pages} pages scraped")

                # Be respectful - add delay between requests
                if self.delay > 0:
                    time.sleep(self.delay)

        self.logger.info(f"Crawling complete. Scraped {pages_scraped} pages from {self.domain}")
        return self.get_results()

    def get_results(self) -> Dict:
        """Get the final results with nonprofit-specific analysis"""
        # Filter out URLs with no keyword matches
        filtered_results = {url: data for url, data in self.results.items() if data['count'] > 0}

        # Sort by keyword count
        sorted_results = dict(sorted(filtered_results.items(),
                                     key=lambda x: x[1]['count'],
                                     reverse=True))

        return {
            'domain_scraped': self.domain,
            'starting_url': self.start_url,
            'total_pages_scraped': len(self.visited_urls),
            'pages_with_keywords': len(sorted_results),
            'keyword_matches': sorted_results,
            'keywords_searched': self.keywords,
            'nonprofit_indicators': self.nonprofit_indicators,
            'scrape_type': 'nonprofit_capacity_building'
        }

    def export_results_to_csv(self, results: Dict, filename: str = None):
        """
        Export results to CSV format with specified columns
        """
        if filename is None:
            domain_name = self.parsed_url.netloc.replace('www.', '').replace('.', '_')
            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"nonprofit_analysis_{domain_name}_{timestamp}.csv"

        try:
            with open(filename, 'w', newline='', encoding='utf-8') as csvfile:
                writer = csv.writer(csvfile)

                # Write header with specified columns
                writer.writerow([
                    'Name', 'focus', 'short description'
                ])

                # Write data rows - one row per page
                for url, data in results['keyword_matches'].items():
                    if data['contexts']:  # Only include pages with content
                        # Collect all unique keywords found on this page
                        all_keywords = set()
                        for context in data['contexts']:
                            all_keywords.update(context['keywords'])

                        unique_keywords_list = ', '.join(sorted(all_keywords))

                        # Placeholder values for fields not directly extractable from current data
                        writer.writerow([
                            data.get('page_title', 'N/A'),  # Name
                            unique_keywords_list,  # focus
                            data.get('page_summary', 'N/A')  # short description
                        ])

                print(f"CSV results with specified columns exported to: {filename}")
                return filename

        except Exception as e:
            print(f"Error exporting CSV: {e}")
            return None

    def export_results_to_file(self, results: Dict, filename: str = None):
        """Export results to a text file with nonprofit-specific formatting"""
        if filename is None:
            # Generate filename based on domain and timestamp
            import datetime
            domain_name = self.parsed_url.netloc.replace('www.', '').replace('.', '_')
            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"nonprofit_capacity_building_analysis_{domain_name}_{timestamp}.txt"

        try:
            with open(filename, 'w', encoding='utf-8') as f:
                f.write("=" * 80 + "\n")
                f.write("NONPROFIT CAPACITY BUILDING ORGANIZATION ANALYSIS\n")
                f.write("=" * 80 + "\n\n")

                f.write(f"Domain analyzed: {results['domain_scraped']}\n")
                f.write(f"Starting URL: {results['starting_url']}\n")
                f.write(f"Total pages scraped: {results['total_pages_scraped']}\n")
                f.write(f"Pages with relevant content: {results['pages_with_keywords']}\n")
                f.write(f"Analysis date: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")

                # Nonprofit-specific indicators
                f.write("=" * 80 + "\n")
                f.write("NONPROFIT CAPACITY BUILDING INDICATORS\n")
                f.write("=" * 80 + "\n\n")

                indicators = results.get('nonprofit_indicators', {})
                f.write(f"Services/Programs mentioned: {indicators.get('services_found', 0)}\n")
                f.write(f"Capacity building mentions: {indicators.get('capacity_building_mentions', 0)}\n")
                f.write(f"Impact/Outcome references: {indicators.get('impact_metrics', 0)}\n\n")

                # Top keywords found
                f.write("=" * 80 + "\n")
                f.write("KEYWORD ANALYSIS SUMMARY\n")
                f.write("=" * 80 + "\n\n")

                keyword_counts = defaultdict(int)
                for url_data in results['keyword_matches'].values():
                    for context in url_data['contexts']:
                        for keyword in context['keywords']:
                            keyword_counts[keyword] += context['text'].lower().count(keyword.lower())

                top_keywords = sorted(keyword_counts.items(), key=lambda x: x[1], reverse=True)[:10]
                f.write("Top 10 keywords found:\n")
                for i, (keyword, count) in enumerate(top_keywords, 1):
                    f.write(f"{i:2d}. {keyword}: {count} mentions\n")
                f.write("\n")

                f.write("=" * 80 + "\n")
                f.write("PAGE SUMMARIES\n")
                f.write("=" * 80 + "\n\n")

                if not results['keyword_matches']:
                    f.write("No pages found containing nonprofit capacity building keywords.\n")
                else:
                    for i, (url, data) in enumerate(results['keyword_matches'].items(), 1):
                        f.write(f"{i}. URL: {url}\n")
                        f.write(f"   Page Title: {data.get('page_title', 'No title')}\n")
                        f.write(f"   Total keyword matches: {data['count']}\n")
                        f.write(f"   Unique content sections: {len(data['contexts'])}\n")
                        f.write(f"   Page Summary: {data.get('page_summary', 'No summary available')}\n\n")
                        f.write("-" * 60 + "\n\n")

            self.logger.info(f"Nonprofit capacity building analysis exported to: {filename}")
            return filename

        except Exception as e:
            self.logger.error(f"Error exporting results to file: {e}")
            return None

# Example usage
if __name__ == "__main__":
    # Example of using the scraper for a nonprofit capacity building organization

    # You can provide any URL from the organization's website
    start_url = "https://www.resilia.com/blog/beyond-grants-innovative-ways-funders-can-support-bipoc-led-nonprofits"

    # You can customize keywords or use the defaults
    custom_keywords = [
        "capacity building", "nonprofit training", "organizational development",
        "leadership development", "board development", "strategic planning",
        "program evaluation", "technical assistance", "consulting services",
        "fundraising", "grant writing", "financial management",
        "diversity equity inclusion", "racial equity", "social justice",
        "case study", "success story", "impact report", "testimonial",
        "online training", "virtual workshops", "coaching", "mentoring",
        "small nonprofit", "emerging nonprofit", "grassroots organization",
        "sustainability", "partnership development", "collaboration"
    ]

    # Create scraper instance
    scraper = NonprofitCapacityBuildingScraper(
        start_url=start_url,
        keywords=None,  # Use None for default nonprofit keywords
        delay=1.0,  # delay between requests
        max_pages=300  # Limit pages for initial analysis
    )

    # Start crawling
    results = scraper.crawl()

    # Export results to both CSV and text formats
    csv_file = scraper.export_results_to_csv(results)
    txt_file = scraper.export_results_to_file(results)

    if csv_file and txt_file:
        print(f"\n✅ Nonprofit capacity building analysis complete!")
        print(f"📊 CSV file (for spreadsheet): {csv_file}")
        print(f"📄 Text file (detailed report): {txt_file}")
        print(f"\n📈 Analysis Summary:")
        print(f"   - Organization: {results['domain_scraped']}")
        print(f"   - Pages analyzed: {results['total_pages_scraped']}")
        print(f"   - Pages with relevant content: {results['pages_with_keywords']}")
        print(f"   - Unique paragraphs found: {sum(len(data['contexts']) for data in results['keyword_matches'].values())}")
        print(f"   - Capacity building mentions: {results['nonprofit_indicators']['capacity_building_mentions']}")
        print(f"   - Impact metrics found: {results['nonprofit_indicators']['impact_metrics']}")
        print(f"   - Services/programs mentioned: {results['nonprofit_indicators']['services_found']}")
    else:
        print("❌ Error: Could not export results to files")

        # Fallback: print summary to console
        print(f"\n=== NONPROFIT CAPACITY BUILDING ANALYSIS ===")
        print(f"Organization: {results['domain_scraped']}")
        print(f"Pages analyzed: {results['total_pages_scraped']}")
        print(f"Pages with relevant content: {results['pages_with_keywords']}")

        print(f"\n=== TOP PAGES WITH RELEVANT CONTENT ===")
        for i, (url, data) in enumerate(list(results['keyword_matches'].items())[:5], 1):
            print(f"\n{i}. {url}")
            print(f"   Page Title: {data.get('page_title', 'No title')}")
            print(f"   Keyword matches: {data['count']}")
            print(f"   Summary: {data.get('page_summary', 'No summary available')}")