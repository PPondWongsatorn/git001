import re
import os
import json
import logging
from pathlib import Path
from typing import List, Dict, Optional, Union, Tuple
from datetime import datetime
import hashlib

class AcademicDocumentSplitter:
    """
    Advanced Splitter for academic documents - Optimized for Vector Database
    """
    
    def __init__(self, 
                 max_chunk_size: int = 1500,
                 overlap_size: int = 150,
                 preserve_tables: bool = True,
                 preserve_sections: bool = True,
                 min_chunk_size: int = 100,
                 quality_threshold: float = 0.5):
        
        self.max_chunk_size = max_chunk_size
        self.overlap_size = overlap_size
        self.min_chunk_size = min_chunk_size
        self.preserve_tables = preserve_tables
        self.preserve_sections = preserve_sections
        self.quality_threshold = quality_threshold
        
        self.section_patterns = [
            (r'^#\s+(.+)$', 1, 'main_header'),
            (r'^##\s+(.+)$', 2, 'sub_header'),
            (r'^###\s+(.+)$', 3, 'sub_sub_header'),
            (r'^[๐-๙]+[\)\.]\s*(.+)$', 4, 'thai_list'),
            (r'^[1-9][0-9]*[\)\.]\s*(.+)$', 4, 'arabic_list'),
            (r'^[ก-ฮ][\)\.]\s*(.+)$', 5, 'thai_alpha_list'),
            (r'^\([๐-๙]+\)\s*(.+)$', 5, 'thai_paren_list'),
            (r'^\([1-9][0-9]*\)\s*(.+)$', 5, 'arabic_paren_list'),
        ]
        
        self.split_strategies = [
            (r'\n(?=#\s)', 'main_header'),
            (r'\n(?=##\s)', 'sub_header'),
            (r'\n(?=###\s)', 'sub_sub_header'),
            (r'\n(?=[๐-๙]+[\)\.]\s)', 'thai_numbered'),
            (r'\n(?=[1-9][0-9]*[\)\.]\s)', 'arabic_numbered'),
            (r'\n(?=\([๐-๙]+\)\s)', 'thai_parentheses'),
            (r'\n(?=\([1-9][0-9]*\)\s)', 'arabic_parentheses'),
            (r'\n(?=[ก-ฮ][\)\.]\s)', 'thai_alpha'),
            (r'\n\n+', 'paragraphs'),
            (r'(?<=\.)\s+(?=[A-Z])', 'sentences'),
        ]
        
        self.table_patterns = [
            r'\|.*\|.*\|',
            r'<table>.*?</table>',
            r'┌.*┐',
            r'╔.*╗',
            r'\+[-=]+\+',
        ]
        
        self.course_code_patterns = [
            r'[๐-๙]{8}',
            r'[0-9]{8}',
            r'[๐-๙]{6}',
            r'[0-9]{6}',
            r'[A-Z]{2,4}[0-9]{3,4}',
        ]
        
        self.document_types = {
            'curriculum': ['หลักสูตร', 'รายวิชา', 'สาขาวิชา', 'ปริญญา'],
            'resolution': ['มติ', 'ที่ประชุม', 'เห็นชอบ', 'อนุมัติ'],
            'modification': ['ปรับปรุง', 'แก้ไข', 'เปลี่ยนแปลง', 'ปรับเปลี่ยน'],
            'rationale': ['เหตุผล', 'ความจำเป็น', 'ที่มาของ'],
            'table': ['ตาราง', 'รายการ', 'สรุป'],
            'appointment': ['แต่งตั้ง', 'อาจารย์', 'กรรมการ'],
            'report': ['รายงาน', 'ผลการ', 'สรุปผล'],
        }
        
        self._setup_logging()
        
    def _setup_logging(self):
        logs_dir = Path("logs")
        logs_dir.mkdir(exist_ok=True)
        
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler(logs_dir / 'document_processing.log', encoding='utf-8'),
                logging.StreamHandler()
            ]
        )
        self.logger = logging.getLogger(__name__)
    
    def read_file(self, file_path: Union[str, Path]) -> str:
        file_path = Path(file_path)
        if not file_path.exists():
            self.logger.error(f"File not found: {file_path}")
            return ""
            
        encodings = ['utf-8', 'cp874', 'tis-620', 'utf-8-sig']
        
        for encoding in encodings:
            try:
                with open(file_path, 'r', encoding=encoding) as file:
                    content = file.read()
                self.logger.debug(f"Successfully read {file_path} with {encoding}")
                return content
            except (UnicodeDecodeError, UnicodeError):
                continue
            except Exception as e:
                self.logger.error(f"Error reading file {file_path}: {e}")
                continue
        
        try:
            with open(file_path, 'r', encoding='utf-8', errors='ignore') as file:
                content = file.read()
            self.logger.warning(f"Read {file_path} with error ignoring")
            return content
        except Exception as e:
            self.logger.error(f"Failed to read {file_path}: {e}")
            return ""
    
    def process_files_recursive(self, folder_path: Union[str, Path]) -> Dict[str, List[Dict]]:
        results = {}
        folder_path = Path(folder_path)
        
        if not folder_path.exists():
            self.logger.error(f"Folder {folder_path} not found!")
            return results
        
        txt_files = list(folder_path.rglob("*.txt"))
        
        if not txt_files:
            self.logger.warning(f"No .txt files found in {folder_path}")
            return results
        
        self.logger.info(f"Found {len(txt_files)} text files in {folder_path}")
        
        processed = 0
        failed = 0
        
        for file_path in txt_files:
            try:
                relative_path = file_path.relative_to(folder_path)
                key = str(relative_path)
                
                processed += 1
                if processed % 10 == 0 or processed == len(txt_files):
                    print(f"Processing... {processed}/{len(txt_files)} ({processed/len(txt_files)*100:.1f}%)")
                
                content = self.read_file(file_path)
                
                if content.strip():
                    chunks = self.split_document(content, source_file=key)
                    if chunks:
                        results[key] = chunks
                        self.logger.debug(f"Successfully processed {key}: {len(chunks)} chunks")
                    else:
                        self.logger.warning(f"No chunks generated for {key}")
                else:
                    self.logger.warning(f"Empty or unreadable file: {key}")
                    failed += 1
                    
            except Exception as e:
                self.logger.error(f"Error processing {file_path}: {e}")
                failed += 1
                continue
        
        self.logger.info(f"Processing complete: {len(results)} files processed, {failed} failed")
        return results
    
    def split_document(self, text: str, source_file: str = "") -> List[Dict]:
        if not text.strip():
            return []
        
        structure = self._analyze_structure(text)
        chunks = self._split_by_structure(text, structure)
        chunks = self._handle_overlaps_and_merge(chunks)
        enriched_chunks = self._add_enhanced_metadata(chunks, structure, source_file)
        
        quality_chunks = [chunk for chunk in enriched_chunks 
                         if chunk['quality_score'] >= self.quality_threshold]
        
        if not quality_chunks and enriched_chunks:
            quality_chunks = [max(enriched_chunks, key=lambda x: x['quality_score'])]
        
        return quality_chunks
    
    def _analyze_structure(self, text: str) -> Dict:
        structure = {
            'title': '',
            'sections': [],
            'tables': [],
            'lists': [],
            'course_codes': set(),
            'document_type': 'general',
            'header_hierarchy': {'main': [], 'sub': [], 'sub_sub': []},
            'metadata': {}
        }
        
        lines = text.split('\n')
        
        for i, line in enumerate(lines):
            line = line.strip()
            if not line:
                continue
            
            for pattern, level, section_type in self.section_patterns:
                match = re.match(pattern, line)
                if match:
                    section_info = {
                        'title': match.group(1).strip(),
                        'level': level,
                        'type': section_type,
                        'start_line': i,
                        'content': '',
                        'line_text': line
                    }
                    structure['sections'].append(section_info)
                    
                    if level == 1:
                        structure['header_hierarchy']['main'].append(section_info)
                    elif level == 2:
                        structure['header_hierarchy']['sub'].append(section_info)
                    elif level == 3:
                        structure['header_hierarchy']['sub_sub'].append(section_info)
                    
                    break
            
            for pattern in self.table_patterns:
                if re.search(pattern, line):
                    structure['tables'].append({
                        'line': i,
                        'content': line,
                        'pattern': pattern
                    })
                    break
            
            for pattern in self.course_code_patterns:
                matches = re.findall(pattern, line)
                for match in matches:
                    structure['course_codes'].add(match)
        
        if structure['header_hierarchy']['main']:
            structure['title'] = structure['header_hierarchy']['main'][0]['title']
        elif structure['header_hierarchy']['sub']:
            structure['title'] = structure['header_hierarchy']['sub'][0]['title']
        elif structure['sections']:
            structure['title'] = structure['sections'][0]['title']
        
        structure['document_type'] = self._classify_document_type(text)
        
        return structure
    
    def _classify_document_type(self, text: str) -> str:
        text_lower = text.lower()
        type_scores = {}
        
        for doc_type, keywords in self.document_types.items():
            score = sum(text_lower.count(keyword.lower()) for keyword in keywords)
            if score > 0:
                type_scores[doc_type] = score
        
        return max(type_scores, key=type_scores.get) if type_scores else 'general'
    
    def _split_by_structure(self, text: str, structure: Dict) -> List[str]:
        chunks = []
        sections = structure['sections']
        lines = text.split('\n')
        
        if not sections:
            return self._fallback_split(text)
        
        for i, section in enumerate(sections):
            start_line = section['start_line']
            
            if i + 1 < len(sections):
                end_line = sections[i + 1]['start_line']
            else:
                end_line = len(lines)
            
            content_lines = lines[start_line:end_line]
            content = '\n'.join(content_lines).strip()
            
            if len(content) <= self.max_chunk_size:
                if len(content) >= self.min_chunk_size:
                    chunks.append(content)
            else:
                sub_chunks = self._intelligent_split_section(content, section)
                chunks.extend(sub_chunks)
        
        return chunks
    
    def _intelligent_split_section(self, content: str, section_info: Dict) -> List[str]:
        for pattern, strategy in self.split_strategies:
            parts = re.split(pattern, content)
            
            if len(parts) > 1:
                result = []
                current_chunk = ""
                
                for part in parts:
                    part = part.strip()
                    if not part:
                        continue
                    
                    potential_chunk = current_chunk + ('\n' if current_chunk else '') + part
                    
                    if len(potential_chunk) <= self.max_chunk_size:
                        current_chunk = potential_chunk
                    else:
                        if current_chunk:
                            result.append(current_chunk)
                        current_chunk = part
                
                if current_chunk:
                    result.append(current_chunk)
                
                result = [chunk for chunk in result if len(chunk) >= self.min_chunk_size]
                
                if result:
                    return result
        
        return self._fallback_split(content)
    
    def _fallback_split(self, text: str) -> List[str]:
        separators = ['\n\n', '\n', '. ', ' ', '']
        return self._recursive_split(text, separators)
    
    def _recursive_split(self, text: str, separators: List[str]) -> List[str]:
        if len(text) <= self.max_chunk_size:
            return [text] if len(text) >= self.min_chunk_size else []
        
        if not separators:
            return [text[i:i+self.max_chunk_size] for i in range(0, len(text), self.max_chunk_size)]
        
        separator = separators[0]
        if separator:
            splits = text.split(separator)
        else:
            splits = [text[i:i+self.max_chunk_size] for i in range(0, len(text), self.max_chunk_size)]
        
        good_splits = []
        for split in splits:
            if len(split) <= self.max_chunk_size:
                if len(split) >= self.min_chunk_size:
                    good_splits.append(split)
            else:
                sub_splits = self._recursive_split(split, separators[1:])
                good_splits.extend(sub_splits)
        
        return self._merge_splits(good_splits, separator)
    
    def _merge_splits(self, splits: List[str], separator: str) -> List[str]:
        if not splits:
            return []
        
        chunks = []
        current_chunk = []
        current_length = 0
        
        for split in splits:
            split = split.strip()
            if not split:
                continue
                
            split_length = len(split)
            separator_length = len(separator) if current_chunk else 0
            potential_length = current_length + split_length + separator_length
            
            if potential_length <= self.max_chunk_size:
                current_chunk.append(split)
                current_length = potential_length
            else:
                if current_chunk:
                    merged = separator.join(current_chunk)
                    if len(merged) >= self.min_chunk_size:
                        chunks.append(merged)
                current_chunk = [split]
                current_length = split_length
        
        if current_chunk:
            merged = separator.join(current_chunk)
            if len(merged) >= self.min_chunk_size:
                chunks.append(merged)
        
        return chunks
    
    def _handle_overlaps_and_merge(self, chunks: List[str]) -> List[str]:
        if not chunks:
            return []
        
        overlapped_chunks = []
        
        for i, chunk in enumerate(chunks):
            if i == 0:
                overlapped_chunks.append(chunk)
            else:
                prev_chunk = chunks[i-1]
                overlap_text = prev_chunk[-self.overlap_size:] if len(prev_chunk) > self.overlap_size else prev_chunk
                overlap_text = self._find_good_overlap_boundary(overlap_text)
                
                combined_chunk = overlap_text + '\n' + chunk
                if len(combined_chunk) <= self.max_chunk_size * 1.2:
                    overlapped_chunks.append(combined_chunk)
                else:
                    overlapped_chunks.append(chunk)
        
        return overlapped_chunks
    
    def _find_good_overlap_boundary(self, text: str) -> str:
        if len(text) <= self.overlap_size:
            return text
        
        sentence_end = -1
        for i in range(len(text)-1, max(0, len(text) - self.overlap_size - 50), -1):
            if text[i] in '.!?。':
                sentence_end = i + 1
                break
        
        if sentence_end > 0:
            return text[sentence_end:].strip()
        
        word_boundary = text.rfind(' ', max(0, len(text) - self.overlap_size))
        if word_boundary > len(text) - self.overlap_size - 20:
            return text[word_boundary:].strip()
        
        return text[-self.overlap_size:]
    
    def _add_enhanced_metadata(self, chunks: List[str], structure: Dict, source_file: str = "") -> List[Dict]:
        enriched_chunks = []
        
        for i, chunk in enumerate(chunks):
            chunk_hash = hashlib.md5(chunk.encode('utf-8')).hexdigest()[:12]
            chunk_analysis = self._analyze_chunk_content(chunk)
            chunk_headers = self._identify_chunk_headers(chunk)
            
            metadata = {
                'chunk_id': i,
                'chunk_hash': chunk_hash,
                'content': chunk,
                'length': len(chunk),
                'word_count': len(chunk.split()),
                'source_file': source_file,
                'document_title': structure.get('title', ''),
                'document_type': structure.get('document_type', 'general'),
                'section_type': self._identify_section_type(chunk),
                'quality_score': self._calculate_quality_score(chunk, chunk_analysis),
                'has_headers': chunk_headers['has_hierarchy'],
                'main_header': chunk_headers['main_headers'][0] if chunk_headers['main_headers'] else '',
                'sub_header': chunk_headers['sub_headers'][0] if chunk_headers['sub_headers'] else '',
                'contains_table': self._contains_table(chunk),
                'contains_course_codes': bool(self._extract_course_codes(chunk)),
                'main_topics': self._extract_topics(chunk)[:5],
                'course_codes': list(self._extract_course_codes(chunk))[:3],
                'created_at': datetime.now().isoformat()
            }
            
            enriched_chunks.append(metadata)
        
        return enriched_chunks
    
    def _identify_chunk_headers(self, chunk: str) -> Dict:
        headers = {
            'main_headers': [],
            'sub_headers': [],
            'sub_sub_headers': [],
            'has_hierarchy': False
        }
        
        lines = chunk.split('\n')
        for line in lines:
            line = line.strip()
            if re.match(r'^#\s+(.+)$', line):
                headers['main_headers'].append(line)
            elif re.match(r'^##\s+(.+)$', line):
                headers['sub_headers'].append(line)
            elif re.match(r'^###\s+(.+)$', line):
                headers['sub_sub_headers'].append(line)
        
        headers['has_hierarchy'] = any([
            headers['main_headers'],
            headers['sub_headers'],
            headers['sub_sub_headers']
        ])
        
        return headers
    
    def _analyze_chunk_content(self, chunk: str) -> Dict:
        analysis = {
            'readability': 0.0,
            'info_density': 0.0,
            'structure': 0.0,
            'language': 0.0
        }
        
        if not chunk.strip():
            return analysis
        
        sentences = re.split(r'[.!?。]', chunk)
        sentences = [s.strip() for s in sentences if s.strip()]
        
        if sentences:
            avg_sentence_length = sum(len(s.split()) for s in sentences) / len(sentences)
            analysis['readability'] = max(0, min(1, 1 - (avg_sentence_length - 10) / 20))
        
        words = chunk.split()
        if words:
            unique_words = set(words)
            analysis['info_density'] = len(unique_words) / len(words)
        
        structure_indicators = 0
        structure_indicators += len(re.findall(r'[๐-๙]+\.', chunk))
        structure_indicators += len(re.findall(r'##+', chunk))
        structure_indicators += len(re.findall(r'\n\n', chunk))
        
        analysis['structure'] = min(1.0, structure_indicators / 5)
        
        thai_chars = len(re.findall(r'[ก-๙]', chunk))
        total_chars = len(re.sub(r'\s', '', chunk))
        analysis['language'] = thai_chars / total_chars if total_chars > 0 else 0
        
        return analysis
    
    def _calculate_quality_score(self, chunk: str, analysis: Dict) -> float:
        weights = {
            'readability': 0.25,
            'info_density': 0.25,
            'structure': 0.25,
            'language': 0.25
        }
        
        score = sum(analysis[key] * weights[key] for key in weights)
        
        length = len(chunk)
        if length < self.min_chunk_size:
            score *= 0.5
        elif length > self.max_chunk_size * 1.5:
            score *= 0.7
        
        if self._contains_table(chunk):
            score += 0.1
        if self._extract_course_codes(chunk):
            score += 0.1
        
        headers = self._identify_chunk_headers(chunk)
        if headers['has_hierarchy']:
            score += 0.05
            
        return min(1.0, max(0.0, score))
    
    def _identify_section_type(self, chunk: str) -> str:
        type_scores = {}
        chunk_lower = chunk.lower()
        
        for doc_type, keywords in self.document_types.items():
            score = sum(chunk_lower.count(keyword.lower()) for keyword in keywords)
            if score > 0:
                type_scores[doc_type] = score
        
        return max(type_scores, key=type_scores.get) if type_scores else 'general'
    
    def _contains_table(self, chunk: str) -> bool:
        for pattern in self.table_patterns:
            if re.search(pattern, chunk, re.DOTALL):
                return True
        return False
    
    def _extract_course_codes(self, chunk: str) -> set:
        codes = set()
        for pattern in self.course_code_patterns:
            matches = re.findall(pattern, chunk)
            codes.update(matches)
        return codes
    
    def _extract_topics(self, chunk: str) -> List[str]:
        topics = []
        
        topics.extend(list(self._extract_course_codes(chunk)))
        
        curriculum_patterns = [
            r'หลักสูตร([^(]+?)(?:\(|$)',
            r'สาขาวิชา([^(]+?)(?:\(|$)',
            r'สาขา([^(]+?)(?:\(|$)'
        ]
        
        for pattern in curriculum_patterns:
            matches = re.findall(pattern, chunk)
            topics.extend([match.strip() for match in matches])
        
        subject_patterns = [
            r'วิชา([ก-๙\s]+?)(?:\s+[A-Z]|\n|$)',
            r'รายวิชา([ก-๙\s]+?)(?:\s+[A-Z]|\n|$)',
        ]
        
        for pattern in subject_patterns:
            matches = re.findall(pattern, chunk)
            topics.extend([match.strip() for match in matches if len(match.strip()) > 3])
        
        org_patterns = [
            r'คณะ([ก-๙\s]+?)(?:\s|$|\.)',
            r'ภาควิชา([ก-๙\s]+?)(?:\s|$|\.)',
            r'สำนัก([ก-๙\s]+?)(?:\s|$|\.)'
        ]
        
        for pattern in org_patterns:
            matches = re.findall(pattern, chunk)
            topics.extend([match.strip() for match in matches if len(match.strip()) > 3])
        
        unique_topics = list(set([topic for topic in topics if len(topic) > 2]))
        return unique_topics[:10]
    
    def save_individual_file_results(self, file_name: str, chunks: List[Dict], output_dir: Path) -> Dict:
        """Save results per file - each file has its own metadata"""
        
        if not chunks:
            return {}
        
        file_stats = self._calculate_file_statistics(file_name, chunks)
        
        safe_filename = re.sub(r'[^\w\s-]', '', Path(file_name).stem)
        safe_filename = re.sub(r'[-\s]+', '_', safe_filename)
        output_path = output_dir / f"{safe_filename}.json"
        
        all_keywords = self._extract_document_keywords(chunks)
        
        file_data = {
            'metadata': {
                'file_info': {
                    'source_file': file_name,
                    'processing_date': datetime.now().isoformat()
                },
                'document_info': {
                    'document_title': chunks[0]['document_title'] if chunks else '',
                    'document_type': chunks[0]['document_type'] if chunks else 'general',
                    'total_chunks': len(chunks),
                    'total_length': sum(c['length'] for c in chunks),
                    'total_words': sum(c['word_count'] for c in chunks)
                },
                'keywords': all_keywords,
                'content_features': {
                    'chunks_with_headers': file_stats['chunks_with_headers'],
                    'chunks_with_tables': file_stats['chunks_with_tables'],
                    'chunks_with_course_codes': file_stats['chunks_with_codes'],
                    'unique_topics': file_stats['unique_topics'][:10],
                    'unique_course_codes': file_stats['unique_codes'][:5]
                },
                'size_distribution': {
                    'min_chunk_size': file_stats['min_size'],
                    'max_chunk_size': file_stats['max_size'],
                    'avg_chunk_size': file_stats['avg_size']
                }
            },
            'chunks': chunks
        }
        
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(file_data, f, ensure_ascii=False, indent=2)
        
        self.logger.info(f"Saved {file_name}: {len(chunks)} chunks -> {output_path.name}")
        
        return file_stats
    
    def _calculate_file_statistics(self, file_name: str, chunks: List[Dict]) -> Dict:
        """Calculate statistics for single file"""
        
        if not chunks:
            return {}
        
        quality_scores = [c['quality_score'] for c in chunks]
        chunk_sizes = [c['length'] for c in chunks]
        
        all_topics = []
        all_codes = []
        for chunk in chunks:
            all_topics.extend(chunk.get('main_topics', []))
            all_codes.extend(chunk.get('course_codes', []))
        
        return {
            'file_name': file_name,
            'total_chunks': len(chunks),
            'avg_quality': sum(quality_scores) / len(quality_scores),
            'min_quality': min(quality_scores),
            'max_quality': max(quality_scores),
            'high_quality_count': len([q for q in quality_scores if q > 0.8]),
            'low_quality_count': len([q for q in quality_scores if q < 0.5]),
            'chunks_with_headers': len([c for c in chunks if c.get('has_headers')]),
            'chunks_with_tables': len([c for c in chunks if c.get('contains_table')]),
            'chunks_with_codes': len([c for c in chunks if c.get('contains_course_codes')]),
            'unique_topics': list(set(all_topics)),
            'unique_codes': list(set(all_codes)),
            'min_size': min(chunk_sizes),
            'max_size': max(chunk_sizes),
            'avg_size': sum(chunk_sizes) / len(chunk_sizes)
        }
    
    def _extract_document_keywords(self, chunks: List[Dict]) -> Dict:
        """Extract important keywords from entire document"""
        
        full_text = ' '.join([chunk['content'] for chunk in chunks])
        
        keywords = {
            'meeting_info': [],
            'people': [],
            'organizations': [],
            'subjects': [],
            'course_codes': [],
            'degrees': [],
            'actions': [],
            'dates': [],
            'locations': []
        }
        
        # 1. Meeting information
        meeting_patterns = [
            r'ที่ประชุม([^ได้พิจารณา]+?)(?:ได้พิจารณา|เมื่อวัน)',
            r'คณะกรรมการ([^ที่ประชุม]+?)(?:ที่ประชุม|ครั้งที่)',
            r'สภา([^ครั้งที่]+?)(?:ครั้งที่|\s)',
            r'ครั้งที่\s*(\d+/\d+)',
            r'การประชุม([^เมื่อ]+?)(?:เมื่อ|ครั้งที่)'
        ]
        
        for pattern in meeting_patterns:
            matches = re.findall(pattern, full_text)
            keywords['meeting_info'].extend([m.strip() for m in matches if len(m.strip()) > 3])
        
        # 2. People names
        people_patterns = [
            r'(?:ศาสตราจารย์|รองศาสตราจารย์|ผู้ช่วยศาสตราจารย์|อาจารย์|ดร\.|นาย|นาง|นางสาว)\s*([ก-๙\s\.]+?)(?:\s|$|,)',
            r'(?:ผศ\.|รศ\.|ศ\.)\s*(?:ดร\.)?\s*([ก-๙\s\.]+?)(?:\s|$|,)',
            r'คณบดี(?:คณะ)?([ก-๙\s]+?)(?:\s|$)',
            r'หัวหน้า(?:ภาควิชา|สาขา)?([ก-๙\s]+?)(?:\s|$)',
            r'ประธาน([ก-๙\s]+?)(?:\s|$|,)',
            r'เลขานุการ\s*([ก-๙\s\.]+?)(?:\s|$|,)'
        ]
        
        for pattern in people_patterns:
            matches = re.findall(pattern, full_text)
            keywords['people'].extend([m.strip() for m in matches if 3 < len(m.strip()) < 50])
        
        # 3. Organizations
        org_patterns = [
            r'คณะ([ก-๙]+?)(?:\s|$|,)',
            r'ภาควิชา([ก-๙\s]+?)(?:\s|$|,)',
            r'สาขาวิชา([ก-๙\s]+?)(?:\s|$|,|\()',
            r'สำนัก([ก-๙\s]+?)(?:\s|$|,)',
            r'สถาบัน([ก-๙\s]+?)(?:\s|$|,)',
            r'มหาวิทยาลัย([ก-๙\s]+?)(?:\s|$|,)',
            r'(King Mongkut\'s Institute[^,\n]+)',
            r'(KMITL)',
            r'([A-Z][a-z]+\s+University[^,\n]*)'
        ]
        
        for pattern in org_patterns:
            matches = re.findall(pattern, full_text)
            keywords['organizations'].extend([m.strip() for m in matches if len(m.strip()) > 2])
        
        # 4. Subjects/Curriculum
        subject_patterns = [
            r'วิชา([ก-๙\s]+?)(?:\s+[A-Z]|\n|$|รหัส)',
            r'รายวิชา([ก-๙\s]+?)(?:\s+[A-Z]|\n|$)',
            r'หลักสูตร([ก-๙\s]+?)(?:\s+\(|$|สาขา)',
            r'([A-Z]{2,4}\s*\d{3,4})\s+([ก-๙\s]+)',
        ]
        
        for pattern in subject_patterns:
            matches = re.findall(pattern, full_text)
            if matches and isinstance(matches[0] if matches else None, tuple):
                keywords['subjects'].extend([' '.join(m).strip() for m in matches])
            else:
                keywords['subjects'].extend([m.strip() for m in matches if len(m.strip()) > 3])
        
        # 5. Course codes
        code_patterns = [
            r'\b([A-Z]{2,4}\d{3,4})\b',
            r'\b(\d{6,8})\b',
            r'\b([๐-๙]{6,8})\b'
        ]
        
        for pattern in code_patterns:
            matches = re.findall(pattern, full_text)
            keywords['course_codes'].extend(matches)
        
        # 6. Degrees
        degree_patterns = [
            r'(ปริญญา[ก-๙]+)',
            r'(ระดับ[ก-๙\s]+)',
            r'(Bachelor[^,\n]*)',
            r'(Master[^,\n]*)',
            r'(Doctor[^,\n]*)',
            r'(PhD[^,\n]*)'
        ]
        
        for pattern in degree_patterns:
            matches = re.findall(pattern, full_text, re.IGNORECASE)
            keywords['degrees'].extend([m.strip() for m in matches if len(m.strip()) > 3])
        
        # 7. Actions/Resolutions
        action_patterns = [
            r'(เห็นชอบ[^,\n]*)',
            r'(อนุมัติ[^,\n]*)',
            r'(เสนอ[^,\n]*)',
            r'(พิจารณา[^,\n]*)',
            r'(แต่งตั้ง[^,\n]*)',
            r'(มอบหมาย[^,\n]*)',
            r'(รับทราบ[^,\n]*)',
            r'(ปรับปรุง[^,\n]*)',
            r'(แก้ไข[^,\n]*)'
        ]
        
        for pattern in action_patterns:
            matches = re.findall(pattern, full_text)
            keywords['actions'].extend([m.strip()[:50] for m in matches if len(m.strip()) > 3])
        
        # 8. Dates
        date_patterns = [
            r'วันที่\s*(\d{1,2}\s*[ก-๙]+\s*\d{4})',
            r'(\d{1,2}/\d{1,2}/\d{4})',
            r'([๐-๙]{1,2}\s+[ก-๙]+\s+พ\.ศ\.\s*[๐-๙]{4})',
            r'(พ\.ศ\.\s*\d{4})',
            r'ปีการศึกษา\s*(\d{4})',
            r'ภาคเรียนที่\s*(\d)/(\d{4})'
        ]
        
        for pattern in date_patterns:
            matches = re.findall(pattern, full_text)
            if matches and isinstance(matches[0] if matches else None, tuple):
                keywords['dates'].extend(['/'.join(m) for m in matches])
            else:
                keywords['dates'].extend(matches)
        
        # 9. Locations
        location_patterns = [
            r'ณ\s+([^,\n]+)',
            r'ห้อง([^,\n]+)',
            r'อาคาร([^,\n]+)',
            r'(ประเทศ[ก-๙]+)',
            r'([A-Z][a-z]+,\s*[A-Z][a-z]+)',
        ]
        
        for pattern in location_patterns:
            matches = re.findall(pattern, full_text)
            keywords['locations'].extend([m.strip() for m in matches if len(m.strip()) > 2])
        
        # Clean and remove duplicates
        for key in keywords:
            keywords[key] = list(set([k for k in keywords[key] if k and len(str(k).strip()) > 0]))
            keywords[key] = keywords[key][:20]
        
        return keywords


def process_year_2568_by_meetings():
    """Process by meeting - each file separate JSON"""
    
    print("Starting Enhanced RAG Document Processing v2.1")
    print("Optimized for Vector Database - Individual File Mode")
    print("=" * 60)
    
    splitter = AcademicDocumentSplitter(
        max_chunk_size=1200,
        overlap_size=150,
        min_chunk_size=200,
        preserve_sections=True,
        preserve_tables=True,
        quality_threshold=0.3
    )
    
    base_folder = Path("ocr_output/ประจำปี 2568")
    
    if not base_folder.exists():
        print(f"Folder not found: {base_folder}")
        return None
    
    meeting_folders = [f for f in base_folder.iterdir() if f.is_dir()]
    
    if not meeting_folders:
        print("No meeting folders found!")
        return None
    
    print(f"Found {len(meeting_folders)} meetings to process\n")
    
    output_base = Path("processed_chunks_2568_individual")
    output_base.mkdir(exist_ok=True)
    
    summary_stats = {
        'meetings': {},
        'totals': {
            'total_meetings': 0,
            'total_files': 0,
            'total_chunks': 0,
            'processing_time': 0
        }
    }
    
    start_time = datetime.now()
    
    for i, meeting_folder in enumerate(sorted(meeting_folders), 1):
        meeting_name = meeting_folder.name
        print(f"\n{'='*60}")
        print(f"[{i}/{len(meeting_folders)}] Processing: {meeting_name}")
        print(f"{'='*60}")
        
        try:
            safe_meeting_name = re.sub(r'[^\w\s-]', '', meeting_name).strip()
            safe_meeting_name = re.sub(r'[-\s]+', '_', safe_meeting_name)
            meeting_output_dir = output_base / safe_meeting_name
            meeting_output_dir.mkdir(exist_ok=True)
            
            meeting_start = datetime.now()
            
            txt_files = list(meeting_folder.glob("*.txt"))
            
            if not txt_files:
                print(f"   No .txt files found in {meeting_name}")
                continue
            
            print(f"   Found {len(txt_files)} files to process")
            
            meeting_file_stats = []
            total_meeting_chunks = 0
            
            for j, txt_file in enumerate(txt_files, 1):
                print(f"   [{j}/{len(txt_files)}] Processing: {txt_file.name}...", end=" ")
                
                content = splitter.read_file(txt_file)
                
                if not content.strip():
                    print("❌ Empty file")
                    continue
                
                chunks = splitter.split_document(content, source_file=txt_file.name)
                
                if not chunks:
                    print("❌ No chunks generated")
                    continue
                
                file_stats = splitter.save_individual_file_results(
                    txt_file.name,
                    chunks,
                    meeting_output_dir
                )
                
                meeting_file_stats.append(file_stats)
                total_meeting_chunks += len(chunks)
                
                print(f"✅ {len(chunks)} chunks (Q: {file_stats['avg_quality']:.2f})")
            
            meeting_end = datetime.now()
            meeting_time = (meeting_end - meeting_start).total_seconds()
            
            print(f"\n   📊 Meeting Summary:")
            print(f"      Files processed: {len(meeting_file_stats)}")
            print(f"      Total chunks: {total_meeting_chunks}")
            print(f"      Processing time: {meeting_time:.1f}s")
            print(f"      Output folder: {meeting_output_dir.name}/")
            
            summary_stats['meetings'][meeting_name] = {
                'files': len(meeting_file_stats),
                'chunks': total_meeting_chunks,
                'processing_time': meeting_time,
                'output_folder': str(meeting_output_dir),
                'file_stats': meeting_file_stats
            }
            
        except Exception as e:
            print(f"   ❌ Error processing {meeting_name}: {e}")
            splitter.logger.error(f"Failed to process {meeting_name}: {e}")
            continue
    
    end_time = datetime.now()
    total_time = (end_time - start_time).total_seconds()
    
    summary_stats['totals'] = {
        'total_meetings': len(summary_stats['meetings']),
        'total_files': sum(m['files'] for m in summary_stats['meetings'].values()),
        'total_chunks': sum(m['chunks'] for m in summary_stats['meetings'].values()),
        'processing_time': total_time,
        'avg_files_per_meeting': sum(m['files'] for m in summary_stats['meetings'].values()) / len(summary_stats['meetings']) if summary_stats['meetings'] else 0,
        'processing_speed_chunks_per_sec': sum(m['chunks'] for m in summary_stats['meetings'].values()) / total_time if total_time > 0 else 0
    }
    
    summary_file = output_base / "00_SUMMARY_ALL_MEETINGS.json"
    with open(summary_file, 'w', encoding='utf-8') as f:
        json.dump(summary_stats, f, ensure_ascii=False, indent=2)
    
    create_summary_report_individual(summary_stats, output_base / "00_SUMMARY_REPORT.txt")
    
    print(f"\n{'='*60}")
    print(f"🎉 ALL MEETINGS PROCESSING COMPLETED!")
    print(f"{'='*60}")
    print(f"Version: 2.1 (Vector DB Optimized - Individual Files)")
    print(f"Meetings processed: {summary_stats['totals']['total_meetings']}")
    print(f"Total files: {summary_stats['totals']['total_files']:,}")
    print(f"Total chunks: {summary_stats['totals']['total_chunks']:,}")
    print(f"Total time: {total_time:.1f} seconds")
    print(f"Speed: {summary_stats['totals']['processing_speed_chunks_per_sec']:.1f} chunks/sec")
    print(f"\n📁 Output structure:")
    print(f"   {output_base.absolute()}/")
    print(f"   ├── 00_SUMMARY_ALL_MEETINGS.json")
    print(f"   ├── 00_SUMMARY_REPORT.txt")
    for meeting in sorted(summary_stats['meetings'].keys())[:3]:
        safe_name = re.sub(r'[^\w\s-]', '', meeting).strip()
        safe_name = re.sub(r'[-\s]+', '_', safe_name)
        print(f"   ├── {safe_name}/")
        print(f"   │   ├── file1.json")
        print(f"   │   ├── file2.json")
        print(f"   │   └── ...")
    if len(summary_stats['meetings']) > 3:
        print(f"   └── ... ({len(summary_stats['meetings']) - 3} more meetings)")
    
    print(f"\n✨ Each file has its own metadata and chunks!")
    
    return summary_stats


def create_summary_report_individual(summary_stats: Dict, report_path: Path):
    """Create summary report for individual files"""
    
    with open(report_path, 'w', encoding='utf-8') as f:
        f.write("RAG DOCUMENT PROCESSING SUMMARY REPORT\n")
        f.write("Version 2.1 - Individual File Mode\n")
        f.write("=" * 60 + "\n\n")
        
        totals = summary_stats['totals']
        f.write("OVERALL STATISTICS:\n")
        f.write(f"   Total meetings processed: {totals['total_meetings']}\n")
        f.write(f"   Total files processed: {totals['total_files']:,}\n")
        f.write(f"   Total chunks generated: {totals['total_chunks']:,}\n")
        f.write(f"   Average files per meeting: {totals['avg_files_per_meeting']:.1f}\n")
        f.write(f"   Processing time: {totals['processing_time']:.1f} seconds\n")
        f.write(f"   Processing speed: {totals['processing_speed_chunks_per_sec']:.1f} chunks/second\n\n")
        
        f.write("OUTPUT STRUCTURE:\n")
        f.write("   Each PDF file is saved as a separate JSON file\n")
        f.write("   Each JSON contains its own metadata and chunks\n")
        f.write("   Files are organized by meeting folders\n\n")
        
        f.write("MEETINGS BREAKDOWN:\n")
        f.write("-" * 60 + "\n")
        
        meetings = sorted(summary_stats['meetings'].items(), key=lambda x: x[1]['chunks'], reverse=True)
        
        for meeting_name, stats in meetings:
            f.write(f"\n{meeting_name}\n")
            f.write(f"   Files: {stats['files']}\n")
            f.write(f"   Total Chunks: {stats['chunks']}\n")
            f.write(f"   Avg Chunks/File: {stats['chunks']/stats['files']:.1f}\n")
            f.write(f"   Processing Time: {stats['processing_time']:.1f}s\n")
            f.write(f"   Output Folder: {Path(stats['output_folder']).name}/\n")
            
            if stats.get('file_stats'):
                f.write(f"   Top Files:\n")
                for i, file_stat in enumerate(sorted(stats['file_stats'], 
                                                     key=lambda x: x['total_chunks'], 
                                                     reverse=True)[:5], 1):
                    f.write(f"      {i}. {file_stat['file_name'][:50]}\n")
                    f.write(f"         Chunks: {file_stat['total_chunks']}, ")
                    f.write(f"Quality: {file_stat['avg_quality']:.2f}\n")
        
        f.write(f"\n\nGenerated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")


def quick_browse_meetings():
    """Browse available meetings"""
    
    base_folder = Path("ocr_output/ประจำปี 2568")
    
    if not base_folder.exists():
        print(f"Folder not found: {base_folder}")
        return
    
    meeting_folders = [f for f in base_folder.iterdir() if f.is_dir()]
    
    if not meeting_folders:
        print("No meeting folders found!")
        return
    
    print(f"Found {len(meeting_folders)} meetings:")
    print("=" * 60)
    
    for i, meeting_folder in enumerate(sorted(meeting_folders), 1):
        txt_files = list(meeting_folder.glob("*.txt"))
        print(f"{i:2d}. {meeting_folder.name}")
        print(f"    Files: {len(txt_files)}")
        
        if txt_files:
            total_size = sum(f.stat().st_size for f in txt_files)
            print(f"    Total size: {total_size/1024:.1f} KB")
        print()


def quick_analyze_file(file_path: str, max_chunk_size: int = 1000):
    """Quick analyze single file"""
    
    splitter = AcademicDocumentSplitter(
        max_chunk_size=max_chunk_size,
        quality_threshold=0.2
    )
    
    content = splitter.read_file(file_path)
    if not content:
        print(f"Cannot read file: {file_path}")
        return
    
    chunks = splitter.split_document(content, source_file=file_path)
    
    print(f"\nFILE ANALYSIS: {Path(file_path).name}")
    print("=" * 50)
    print(f"File size: {len(content):,} characters")
    print(f"Generated chunks: {len(chunks)}")
    
    if chunks:
        avg_quality = sum(c['quality_score'] for c in chunks) / len(chunks)
        print(f"Average quality: {avg_quality:.3f}")
        print(f"Document type: {chunks[0]['document_type']}")
        print(f"Document title: {chunks[0]['document_title'][:60]}...")
        
        total_headers = sum(1 for c in chunks if c.get('has_headers'))
        print(f"Chunks with headers: {total_headers}")
        
        print(f"\nCHUNK BREAKDOWN:")
        for i, chunk in enumerate(chunks[:5]):
            print(f"  [{i+1}] {chunk['length']} chars, Q:{chunk['quality_score']:.3f}, "
                  f"Type:{chunk['section_type']}, Headers:{chunk['has_headers']}")
        
        if len(chunks) > 5:
            print(f"  ... and {len(chunks)-5} more chunks")
    
    return chunks


if __name__ == "__main__":
    print("Enhanced RAG Document Processing v2.1")
    print("Optimized for Vector Database")
    print("=" * 60)
    print("\nChoose Mode:")
    print("1. Process all meetings (Individual Files Mode) ⭐")
    print("2. Browse available meetings")
    print("3. Quick analyze single file")
    
    mode = input("\nSelect mode (1-3): ").strip() or "1"
    
    if mode == "1":
        stats = process_year_2568_by_meetings()
    elif mode == "2":
        quick_browse_meetings()
    elif mode == "3":
        file_path = input("Enter file path: ").strip()
        if file_path:
            quick_analyze_file(file_path, max_chunk_size=1000)
    else:
        print("Invalid mode selected")