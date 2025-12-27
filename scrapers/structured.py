"""
Structured Data Scrapers

Extract structured data from web pages:
- Tables
- Lists
- JSON-LD structured data
- Microdata
"""

import json
import re
from typing import Any, Dict, List, Optional
from dataclasses import dataclass, field
import logging

from .base import WebScraper, ScrapedContent, ContentExtractor

logger = logging.getLogger(__name__)


@dataclass
class TableData:
    """Extracted table data."""
    headers: List[str]
    rows: List[List[str]]
    caption: Optional[str] = None
    source_url: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "headers": self.headers,
            "rows": self.rows,
            "caption": self.caption,
            "source_url": self.source_url,
            "row_count": len(self.rows),
        }
    
    def to_records(self) -> List[Dict[str, str]]:
        """Convert table to list of dictionaries."""
        if not self.headers:
            return []
        return [
            dict(zip(self.headers, row))
            for row in self.rows
        ]
    
    def to_belief_text(self) -> str:
        """Convert to text for belief extraction."""
        lines = []
        if self.caption:
            lines.append(f"Table: {self.caption}")
        if self.headers:
            lines.append(" | ".join(self.headers))
        for row in self.rows[:10]:  # Limit rows
            lines.append(" | ".join(str(cell) for cell in row))
        return "\n".join(lines)


@dataclass
class ListData:
    """Extracted list data."""
    items: List[str]
    list_type: str  # ordered, unordered
    nested_items: Dict[int, List[str]] = field(default_factory=dict)
    source_url: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "items": self.items,
            "list_type": self.list_type,
            "nested_items": self.nested_items,
            "source_url": self.source_url,
            "item_count": len(self.items),
        }


@dataclass
class JSONLDData:
    """Extracted JSON-LD structured data."""
    type: str
    data: Dict[str, Any]
    source_url: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "type": self.type,
            "data": self.data,
            "source_url": self.source_url,
        }


class TableScraper(WebScraper):
    """
    Scraper specialized for extracting tables from web pages.
    """
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
    
    async def scrape(self, url: str, **kwargs) -> ScrapedContent:
        """Scrape page and extract all tables."""
        html, status_code = await self.fetch_html(url)
        
        tables = self.extract_tables(html, url)
        
        return ScrapedContent(
            url=url,
            title=self.content_extractor.extract_title(html),
            content="\n\n".join(t.to_belief_text() for t in tables),
            metadata={
                "tables": [t.to_dict() for t in tables],
                "table_count": len(tables),
            },
            status_code=status_code,
        )
    
    def extract_tables(self, html: str, url: str) -> List[TableData]:
        """Extract all tables from HTML."""
        tables = []
        
        # Find all table elements
        table_pattern = re.compile(
            r'<table[^>]*>(.*?)</table>',
            re.DOTALL | re.IGNORECASE
        )
        
        for match in table_pattern.finditer(html):
            table_html = match.group(1)
            table = self._parse_table(table_html, url)
            if table and (table.headers or table.rows):
                tables.append(table)
        
        return tables
    
    def _parse_table(self, table_html: str, url: str) -> TableData:
        """Parse a single table."""
        headers = []
        rows = []
        caption = None
        
        # Extract caption
        caption_match = re.search(
            r'<caption[^>]*>([^<]+)</caption>',
            table_html, re.IGNORECASE
        )
        if caption_match:
            caption = self._clean_cell(caption_match.group(1))
        
        # Extract headers from thead or first row with th
        header_pattern = re.compile(r'<th[^>]*>(.*?)</th>', re.DOTALL | re.IGNORECASE)
        header_matches = header_pattern.findall(table_html)
        if header_matches:
            headers = [self._clean_cell(h) for h in header_matches]
        
        # Extract rows
        row_pattern = re.compile(r'<tr[^>]*>(.*?)</tr>', re.DOTALL | re.IGNORECASE)
        cell_pattern = re.compile(r'<t[dh][^>]*>(.*?)</t[dh]>', re.DOTALL | re.IGNORECASE)
        
        for row_match in row_pattern.finditer(table_html):
            row_html = row_match.group(1)
            cells = cell_pattern.findall(row_html)
            
            if cells:
                cleaned_cells = [self._clean_cell(c) for c in cells]
                
                # Check if this is a header row
                if '<th' in row_html.lower() and not headers:
                    headers = cleaned_cells
                else:
                    rows.append(cleaned_cells)
        
        return TableData(
            headers=headers,
            rows=rows,
            caption=caption,
            source_url=url,
        )
    
    def _clean_cell(self, cell: str) -> str:
        """Clean cell content."""
        # Remove HTML tags
        text = re.sub(r'<[^>]+>', '', cell)
        # Normalize whitespace
        text = re.sub(r'\s+', ' ', text)
        return text.strip()
    
    async def scrape_table(self, url: str, table_index: int = 0) -> Optional[TableData]:
        """Scrape a specific table from a URL."""
        html, _ = await self.fetch_html(url)
        tables = self.extract_tables(html, url)
        
        if table_index < len(tables):
            return tables[table_index]
        return None


class ListScraper(WebScraper):
    """
    Scraper specialized for extracting lists from web pages.
    """
    
    async def scrape(self, url: str, **kwargs) -> ScrapedContent:
        """Scrape page and extract all lists."""
        html, status_code = await self.fetch_html(url)
        
        lists = self.extract_lists(html, url)
        
        return ScrapedContent(
            url=url,
            title=self.content_extractor.extract_title(html),
            content="\n".join(
                "\n".join(f"- {item}" for item in lst.items)
                for lst in lists
            ),
            metadata={
                "lists": [l.to_dict() for l in lists],
                "list_count": len(lists),
            },
            status_code=status_code,
        )
    
    def extract_lists(self, html: str, url: str) -> List[ListData]:
        """Extract all lists from HTML."""
        lists = []
        
        # Ordered lists
        ol_pattern = re.compile(r'<ol[^>]*>(.*?)</ol>', re.DOTALL | re.IGNORECASE)
        for match in ol_pattern.finditer(html):
            items = self._extract_list_items(match.group(1))
            if items:
                lists.append(ListData(
                    items=items,
                    list_type="ordered",
                    source_url=url,
                ))
        
        # Unordered lists
        ul_pattern = re.compile(r'<ul[^>]*>(.*?)</ul>', re.DOTALL | re.IGNORECASE)
        for match in ul_pattern.finditer(html):
            items = self._extract_list_items(match.group(1))
            if items:
                lists.append(ListData(
                    items=items,
                    list_type="unordered",
                    source_url=url,
                ))
        
        return lists
    
    def _extract_list_items(self, list_html: str) -> List[str]:
        """Extract items from list HTML."""
        items = []
        
        li_pattern = re.compile(r'<li[^>]*>(.*?)</li>', re.DOTALL | re.IGNORECASE)
        
        for match in li_pattern.finditer(list_html):
            item_html = match.group(1)
            # Remove nested lists
            item_html = re.sub(r'<[ou]l[^>]*>.*?</[ou]l>', '', item_html, flags=re.DOTALL | re.IGNORECASE)
            # Clean text
            text = re.sub(r'<[^>]+>', '', item_html)
            text = re.sub(r'\s+', ' ', text).strip()
            
            if text:
                items.append(text)
        
        return items


class JSONLDExtractor:
    """
    Extract JSON-LD structured data from web pages.
    """
    
    def __init__(self, content_extractor: Optional[ContentExtractor] = None):
        self.content_extractor = content_extractor or ContentExtractor()
    
    def extract(self, html: str, url: str) -> List[JSONLDData]:
        """Extract all JSON-LD scripts from HTML."""
        results = []
        
        # Find JSON-LD script tags
        pattern = re.compile(
            r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
            re.DOTALL | re.IGNORECASE
        )
        
        for match in pattern.finditer(html):
            try:
                json_text = match.group(1).strip()
                data = json.loads(json_text)
                
                # Handle single object or array
                if isinstance(data, list):
                    for item in data:
                        results.append(self._parse_jsonld(item, url))
                else:
                    results.append(self._parse_jsonld(data, url))
            
            except json.JSONDecodeError as e:
                logger.warning(f"Failed to parse JSON-LD: {e}")
        
        return [r for r in results if r is not None]
    
    def _parse_jsonld(self, data: Dict, url: str) -> Optional[JSONLDData]:
        """Parse a single JSON-LD object."""
        if not isinstance(data, dict):
            return None
        
        # Get type
        ld_type = data.get('@type', 'Unknown')
        if isinstance(ld_type, list):
            ld_type = ld_type[0] if ld_type else 'Unknown'
        
        return JSONLDData(
            type=ld_type,
            data=data,
            source_url=url,
        )
    
    def extract_articles(self, html: str, url: str) -> List[Dict]:
        """Extract Article type JSON-LD."""
        all_data = self.extract(html, url)
        return [
            d.data for d in all_data
            if d.type in ['Article', 'NewsArticle', 'BlogPosting']
        ]
    
    def extract_products(self, html: str, url: str) -> List[Dict]:
        """Extract Product type JSON-LD."""
        all_data = self.extract(html, url)
        return [d.data for d in all_data if d.type == 'Product']
    
    def extract_organizations(self, html: str, url: str) -> List[Dict]:
        """Extract Organization type JSON-LD."""
        all_data = self.extract(html, url)
        return [
            d.data for d in all_data
            if d.type in ['Organization', 'LocalBusiness', 'Corporation']
        ]
    
    def extract_events(self, html: str, url: str) -> List[Dict]:
        """Extract Event type JSON-LD."""
        all_data = self.extract(html, url)
        return [d.data for d in all_data if 'Event' in d.type]
    
    def extract_faqs(self, html: str, url: str) -> List[Dict]:
        """Extract FAQ type JSON-LD."""
        all_data = self.extract(html, url)
        faqs = []
        
        for d in all_data:
            if d.type == 'FAQPage':
                main_entity = d.data.get('mainEntity', [])
                for item in main_entity:
                    if item.get('@type') == 'Question':
                        faqs.append({
                            'question': item.get('name'),
                            'answer': item.get('acceptedAnswer', {}).get('text'),
                        })
        
        return faqs


class StructuredDataScraper(WebScraper):
    """
    Scraper that extracts all types of structured data.
    """
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.table_scraper = TableScraper(**kwargs)
        self.list_scraper = ListScraper(**kwargs)
        self.jsonld_extractor = JSONLDExtractor()
    
    async def scrape(self, url: str, **kwargs) -> ScrapedContent:
        """Scrape all structured data from a URL."""
        html, status_code = await self.fetch_html(url)
        
        # Extract all types
        tables = self.table_scraper.extract_tables(html, url)
        lists = self.list_scraper.extract_lists(html, url)
        jsonld = self.jsonld_extractor.extract(html, url)
        
        # Build content
        content_parts = []
        
        if jsonld:
            content_parts.append("=== Structured Data ===")
            for data in jsonld:
                content_parts.append(f"Type: {data.type}")
                content_parts.append(json.dumps(data.data, indent=2)[:500])
        
        if tables:
            content_parts.append("\n=== Tables ===")
            for table in tables:
                content_parts.append(table.to_belief_text())
        
        if lists:
            content_parts.append("\n=== Lists ===")
            for lst in lists:
                content_parts.append("\n".join(f"- {item}" for item in lst.items[:20]))
        
        return ScrapedContent(
            url=url,
            title=self.content_extractor.extract_title(html),
            content="\n\n".join(content_parts),
            metadata={
                "tables": [t.to_dict() for t in tables],
                "lists": [l.to_dict() for l in lists],
                "jsonld": [d.to_dict() for d in jsonld],
                "table_count": len(tables),
                "list_count": len(lists),
                "jsonld_count": len(jsonld),
            },
            status_code=status_code,
        )
