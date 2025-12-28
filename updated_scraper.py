import datetime
import requests
import time
import logging
import pandas as pd
import re
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse, urlunparse
from urllib.robotparser import RobotFileParser
from collections import defaultdict, Counter
from typing import Set, List, Dict


class NonprofitCapacityBuildingScraper:
    def __init__(self,
                 start_url: str,
                 keywords: List[str] = None,
                 delay: float = 1.0,
                 max_pages: int = 100):
        """
        Initialize the nonprofit capacity building website scraper
        """
        self.start_url = start_url

        if keywords is None:
            keywords = self.get_default_nonprofit_keywords()
        self.keywords = [kw.lower() for kw in keywords]

        self.delay = delay
        self.max_pages = max_pages

        # Parse domain
        self.parsed_url = urlparse(start_url)
        self.domain = f"{self.parsed_url.scheme}://{self.parsed_url.netloc}"
        self.base_url = self.domain

        # Crawl state
        self.visited_urls: Set[str] = set()
        self.to_visit: List[str] = [self.base_url, start_url]
        self.results: Dict[str, Dict] = defaultdict(lambda: {
            'count': 0,
            'contexts': [],
            'page_title': '',
            'page_summary': ''
        })

        # Standard nonprofit indicators
        self.nonprofit_indicators = {
            'services_found': 0,
            'capacity_building_mentions': 0,
            'impact_metrics': 0
        }

        # Five new criteria
        self.criteria_keywords = {
            'pricing_models': [
                'cost', 'fee', 'price', 'subscription',
                'per person', 'sliding scale', 'membership fee', '$'
            ],
            'impact_analysis': [
                'outcome', 'evaluation', 'success',
                'metrics', 'measure', 'assessment',
                'impact report', 'results'
            ],
            'modalities': [
                'online', 'virtual', 'in-person', 'hybrid',
                'self-paced', 'synchronous', 'asynchronous', 'blended'
            ],
            'peer_coaching': [
                'peer', 'cohort', 'network', 'exchange',
                'community of practice'
            ],
            'cultural_relevance': [
                'bipoc', 'people of color', 'culturally relevant',
                'diversity equity inclusion', 'racial equity', 'minority-led'
            ]
        }
        # Initialize counters for each criterion
        for crit in self.criteria_keywords:
            self.nonprofit_indicators[f"{crit}_mentions"] = 0

        # HTTP session
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent':
                'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                '(KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        })

        # Logging
        logging.basicConfig(level=logging.INFO)
        self.logger = logging.getLogger(__name__)

        # Respect robots.txt
        self.check_robots_txt()

        self.logger.info(f"Initialized scraper for {self.domain}")

    def get_default_nonprofit_keywords(self) -> List[str]:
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
        try:
            parsed = urlparse(url)
            if parsed.netloc != self.parsed_url.netloc:
                return False

            skip_ext = {'.pdf', '.jpg', '.png', '.css', '.js', '.zip'}
            if any(url.lower().endswith(ext) for ext in skip_ext):
                return False
            # Skip blogs, login pages, FAQs and other non-core sections
            skip_paths = {
                    '/admin', '/api/',         # existing
                    '/login', '/logout',       # auth
                    '/blog', '/blogs',         # blog sections
                    '/faq', '/faqs',
                    '/download', '/news'}      # FAQ sections
            if any(sp in parsed.path.lower() for sp in skip_paths):
                return False

            return True
        except Exception:
            return False

    def extract_links(self, soup: BeautifulSoup, current_url: str) -> List[str]:
        links, priority_links = [], []
        priority_kw = [
            'services', 'programs', 'training', 'about',
            'impact', 'case-studies', 'testimonials'
        ]

        for a in soup.find_all('a', href=True):
            href = a['href']
            absolute = urljoin(current_url, href)
            parsed = urlparse(absolute)
            clean = urlunparse((parsed.scheme, parsed.netloc, parsed.path, '', '', ''))

            if self.is_valid_url(clean) and clean not in self.visited_urls:
                text = a.get_text().lower()
                is_pri = any(k in clean.lower() or k in text for k in priority_kw)
                (priority_links if is_pri else links).append(clean)

        return priority_links + links

    def analyze_nonprofit_indicators(self, soup: BeautifulSoup, url: str):
        text = soup.get_text().lower()

        # services/programs
        for term in ['service', 'program', 'offering', 'solution']:
            self.nonprofit_indicators['services_found'] += text.count(term)

        # capacity building
        for term in ['capacity building', 'organizational development', 'training', 'coaching']:
            self.nonprofit_indicators['capacity_building_mentions'] += text.count(term)

        # impact metrics
        for term in ['impact', 'outcome', 'result', 'effectiveness', 'evaluation']:
            self.nonprofit_indicators['impact_metrics'] += text.count(term)

    def analyze_criteria(self, text: str, url: str, soup: BeautifulSoup):
        lower = text.lower()

        for crit, kws in self.criteria_keywords.items():
            for kw in kws:
                count = lower.count(kw)
                if count:
                    # Increment counter
                    self.nonprofit_indicators[f"{crit}_mentions"] += count

                    # Capture one snippet
                    para = soup.find(
                        lambda tag:
                        tag.name in ['p', 'li'] and
                        kw in tag.get_text().lower()
                    )
                    if para:
                        snippet = ' '.join(para.get_text().split())[:150]
                        self.results[url].setdefault(f"{crit}_contexts", []).append(snippet)
                    break

    def generate_page_summary(self,
                              soup: BeautifulSoup,
                              url: str,
                              found_keywords: List[str]) -> str:
        title_tag = soup.find('title')
        page_title = title_tag.get_text().strip() if title_tag else "No title"

        headings = [h.get_text().strip()
                    for h in soup.find_all(['h1', 'h2', 'h3'])
                    if h.get_text().strip()]

        text = soup.get_text().replace('\n', ' ')
        sentences = [s.strip() for s in text.split('.') if len(s.strip()) > 20]

        key_sentences = []
        for s in sentences[:50]:
            sl = s.lower()
            if any(kw in sl for kw in found_keywords):
                key_sentences.append(s.strip())
                if len(key_sentences) >= 3:
                    break

        cnt = Counter()
        for kw in found_keywords:
            cnt[kw] = text.lower().count(kw)
        top_kw = [f"{kw} ({c})" for kw, c in cnt.most_common(5)]

        parts = [f"Page: {page_title}"]
        if headings:
            parts.append(f"Sections: {', '.join(headings[:3])}")
        if top_kw:
            parts.append(f"Topics: {', '.join(top_kw)}")
        if key_sentences:
            parts.append(f"Excerpt: {' | '.join(key_sentences[:2])}")

        return " • ".join(parts)

    def calculate_text_similarity(self, text1: str, text2: str) -> float:
        w1, w2 = set(text1.lower().split()), set(text2.lower().split())
        if not w1 or not w2:
            return 0.0
        inter = w1 & w2
        union = w1 | w2
        return len(inter) / len(union)

    def is_duplicate_content(self,
                             new_text: str,
                             existing_contexts: List[str],
                             threshold: float = 0.8) -> bool:
        for ex in existing_contexts:
            if self.calculate_text_similarity(new_text, ex) >= threshold:
                return True
        return False

    def search_keywords_in_text(self,
                                text: str,
                                url: str,
                                soup: BeautifulSoup):
        text_lower = text.lower()
        found_paras = []
        found_on_page = []

        for kw in self.keywords:
            if kw in text_lower:
                found_on_page.append(kw)
                paras = soup.find_all(
                    ['p', 'div', 'section', 'li', 'td', 'h1', 'h2']
                )
                for p in paras:
                    t = p.get_text().strip()
                    if kw in t.lower() and len(t) > len(kw) + 10:
                        clean = ' '.join(t.split())
                        all_ctx = []
                        for d in self.results.values():
                            all_ctx += [c['text'] for c in d['contexts']]
                        if not self.is_duplicate_content(clean, all_ctx + [c['text'] for c in found_paras]):
                            kws = [k for k in self.keywords if k in clean.lower()]
                            found_paras.append({
                                'text': clean,
                                'keywords': kws,
                                'primary_keyword': kw
                            })

        if found_on_page:
            title_tag = soup.find('title')
            self.results[url]['page_title'] = title_tag.get_text().strip() \
                if title_tag else "No title"
            self.results[url]['page_summary'] = self.generate_page_summary(
                soup, url, found_on_page
            )

        for pd in found_paras:
            self.results[url]['contexts'].append(pd)
            for k in pd['keywords']:
                self.results[url]['count'] += pd['text'].lower().count(k)

    def scrape_page(self, url: str) -> bool:
        try:
            self.logger.info(f"Scraping: {url}")
            resp = self.session.get(url, timeout=10)
            resp.raise_for_status()

            ctype = resp.headers.get('content-type', '').lower()
            if 'text/html' not in ctype:
                return False

            if 'text/html' not in resp.headers.get('content-type', '').lower():
                return False

            soup = BeautifulSoup(resp.content, 'html.parser')
            for selector in ['header', 'nav', '.top-bar', '.navbar', '.site-header', '.site-nav']:
                for elem in soup.select(selector):
                    elem.decompose()

            for tag in soup(["script", "style"]):
                tag.decompose()

            text = soup.get_text()

            self.analyze_nonprofit_indicators(soup, url)
            self.analyze_criteria(text, url, soup)
            self.search_keywords_in_text(text, url, soup)

            for link in self.extract_links(soup, url):
                if link not in self.to_visit:
                    self.to_visit.append(link)
            return True

        except Exception as e:
            self.logger.error(f"Error scraping {url}: {e}")
            return False

    def crawl(self):
        self.logger.info(f"Starting crawl of {self.domain}")
        pages = 0
        while self.to_visit and pages < self.max_pages:
            u = self.to_visit.pop(0)
            if u in self.visited_urls:
                continue
            self.visited_urls.add(u)
            if self.scrape_page(u):
                pages += 1
                if pages % 10 == 0:
                    self.logger.info(f"Scraped {pages}/{self.max_pages}")
                if self.delay:
                    time.sleep(self.delay)

        self.logger.info(f"Crawl complete: {pages} pages")
        return self.get_results()

    def get_results(self) -> Dict:
        filtered = {u: d for u, d in self.results.items() if d['count'] > 0}
        sorted_res = dict(sorted(filtered.items(),
                                 key=lambda x: x[1]['count'],
                                 reverse=True))

        # count contexts per criterion
        criteria_snippets = {
            crit: sum(len(d.get(f"{crit}_contexts", [])) for d in sorted_res.values())
            for crit in self.criteria_keywords
        }

        return {
            'domain_scraped': self.domain,
            'starting_url': self.start_url,
            'total_pages_scraped': len(self.visited_urls),
            'pages_with_keywords': len(sorted_res),
            'keyword_matches': sorted_res,
            'keywords_searched': self.keywords,
            'nonprofit_indicators': self.nonprofit_indicators,
            'criteria_snippets': criteria_snippets,
            'scrape_type': 'nonprofit_capacity_building'
        }

    def export_results_to_file(self, results: Dict, filename: str = None):
        if filename is None:
            domain_name = self.parsed_url.netloc.replace('www.', '').replace('.com', '')
            filename = f"analysis_{domain_name}.txt"

        try:
            with open(filename, 'w', encoding='utf-8') as f:
                f.write("=" * 80 + "\n")
                f.write("NONPROFIT CAPACITY BUILDING ORGANIZATION ANALYSIS\n")
                f.write("=" * 80 + "\n\n")

                f.write(f"Domain analyzed: {results['domain_scraped']}\n")
                f.write(f"Starting URL: {results['starting_url']}\n")
                f.write(f"Total pages scraped: {results['total_pages_scraped']}\n")
                f.write(f"Pages with relevant content: {results['pages_with_keywords']}\n")
                f.write(f"Analysis date: {datetime.datetime.now()}\n\n")

                # Five criteria summary
                f.write("=== FIVE CRITERIA SUMMARY ===\n\n")
                for crit in self.criteria_keywords:
                    pretty = crit.replace('_', ' ').title()
                    mentions = results['nonprofit_indicators'][f"{crit}_mentions"]
                    pages_with = results['criteria_snippets'][crit]
                    f.write(f"{pretty}:\n")
                    f.write(f"  Mentions found: {mentions}\n")
                    f.write(f"  Pages with contexts: {pages_with}\n")

                    # sample snippet
                    sample = None
                    for url, data in results['keyword_matches'].items():
                        ctxs = data.get(f"{crit}_contexts")
                        if ctxs:
                            sample = ctxs[0]
                            break
                    if sample:
                        summary = self.summarize_text(sample)
                        f.write(f"  Summary: {summary}\n")
                    f.write("\n")

                # original summary section...
                f.write("=" * 80 + "\n")
                f.write("PAGE SUMMARIES\n")
                f.write("=" * 80 + "\n\n")
                if not results['keyword_matches']:
                    f.write("No pages found containing keywords.\n")
                else:
                    for i, (url, data) in enumerate(results['keyword_matches'].items(), 1):
                        f.write(f"{i}. URL: {url}\n")
                        f.write(f"   Title: {data.get('page_title','No title')}\n")
                        f.write(f"   Matches: {data['count']}\n")
                        f.write(f"   Summary: {data.get('page_summary','No summary')}\n\n")
                        f.write("-" * 60 + "\n\n")

            self.logger.info(f"Exported analysis to: {filename}")
            return filename

        except Exception as e:
            self.logger.error(f"Error exporting to file: {e}")
            return None

    def summarize_text(self, text: str, num_sentences: int = 2) -> str:
        """
        Naïve 2-sentence extractor:
         - Splits on punctuation, returns up to num_sentences.
        """
        # split on ., ! or ?
        parts = re.split(r'(?<=[\.!?])\s+', text.strip())
        return ' '.join(parts[:num_sentences]).strip()

    def export_results_to_excel(self, results: Dict, filename: str = None):
        """
        Multi‐sheet Excel with guaranteed data in sheets 2–6 and numeric pricing.
        """
        if filename is None:
            domain = self.parsed_url.netloc.replace('www.', '').replace('.com', '')
            filename = f"analysis_{domain}.xlsx"

        # 1) Keyword-matched pages
        matches = []
        for url, data in results.get('keyword_matches', {}).items():
            matches.append({
                'URL': url,
                'Title': data.get('page_title', ''),
                'Keyword Count': data['count'],
                'Summary': data.get('page_summary', ''),
                'Contexts': ' || '.join([c['text'] for c in data['contexts']])
            })
        df_matches = pd.DataFrame(matches)

        # Helper to parse dollar string -> float
        def to_number(amount_str):
            try:
                return float(re.sub(r'[^\d\.]', '', amount_str))
            except:
                return None

        # 2) Comparative Pricing
        pricing = []
        # a) explicit pricing_index
        for provider, items in results.get('pricing_index', {}).items():
            for it in items:
                amt = it.get('amount', '')
                pricing.append({
                    'Provider': provider,
                    'Amount ($)': amt,
                    'Amount Num': to_number(amt),
                    'Unit': it.get('unit', ''),
                    'Summary': self.summarize_text(it.get('snippet', ''))
                })
        # b) fallback: page_summary if pricing sheet is still empty
        if not pricing:
            for url, data in results.get('keyword_matches', {}).items():
                title = data.get('page_title', url)
                summary = data.get('page_summary', '').lower()
                # if page_summary mentions any pricing term
                if any(kw in summary for kw in self.criteria_keywords['pricing_models']):
                    # try to grab first $x from summary
                    m = re.search(r'\$\s*\d[\d,\.]*', summary)
                    amt = m.group(0) if m else ''
                    pricing.append({
                        'Provider': title,
                        'Amount ($)': amt,
                        'Amount Num': to_number(amt),
                        'Unit': '',
                        'Summary': self.summarize_text(data.get('page_summary',''))
                    })
        df_pricing = pd.DataFrame(pricing)

        # Generic sheet‐builder: tries explicit docs, then page_summary fallback
        def build_sheet(index_key, crit_keys, col):
            rows = []
            # first pass: explicit docs
            for provider, docs in results.get(index_key, {}).items():
                for raw in docs:
                    rows.append({
                        'Provider': provider,
                        col: self.summarize_text(raw)
                    })
            # fallback: scan page_summary
            if not rows:
                for url, data in results.get('keyword_matches', {}).items():
                    title = data.get('page_title', url)
                    summ = data.get('page_summary','').lower()
                    if any(kw in summ for kw in crit_keys):
                        rows.append({
                            'Provider': title,
                            col: self.summarize_text(data.get('page_summary',''))
                        })
            return pd.DataFrame(rows)

        # 3) Peer Learning
        df_peer = build_sheet(
            'peer_learning_docs',
            self.criteria_keywords['peer_coaching'],
            'Peer Learning Summary'
        )

        # 4) Impact Tracking
        df_impact = build_sheet(
            'impact_tracking_docs',
            self.criteria_keywords['impact_analysis'],
            'Impact Tracking Summary'
        )

        # 5) Values & Frameworks
        # note: use the same keyword list you used when extracting them
        vf_keys = ['value','framework','theory','approach','model']
        df_values = build_sheet(
            'values_frameworks_docs',
            vf_keys,
            'Values/Frameworks Summary'
        )

        # 6) Recommendations
        df_recs = pd.DataFrame({
            'Recommendation': results.get('strategic_recommendations', [])
        })

        # Write all sheets and autofit columns
        with pd.ExcelWriter(filename, engine='xlsxwriter') as writer:
            sheets = {
                'Keyword Matches': df_matches,
                'Pricing Index':   df_pricing,
                'Peer Learning':   df_peer,
                'Impact Tracking': df_impact,
                'Values & Frameworks': df_values,
                'Recommendations': df_recs
            }
            for name, df in sheets.items():
                df.to_excel(writer, sheet_name=name, index=False)
                ws = writer.sheets[name]
                for idx, col in enumerate(df.columns):
                    max_len = max(
                        df[col].astype(str).map(len).max() if not df.empty else 0,
                        len(col)
                    ) + 2
                    ws.set_column(idx, idx, max_len)

        self.logger.info(f"Exported Excel workbook to: {filename}")
        return filename


if __name__ == "__main__":
    start_url = "https://aorta.coop/for-groups"
    scraper = NonprofitCapacityBuildingScraper(
        start_url=start_url,
        keywords=None,
        delay=1.0,
        max_pages=300
    )
    results = scraper.crawl()
    excel_file = scraper.export_results_to_excel(results)
    txt_file = scraper.export_results_to_file(results)
    if txt_file:
        print(f"✅ Analysis exported to {txt_file}")
    else:
        print("❌ Failed to export analysis")
