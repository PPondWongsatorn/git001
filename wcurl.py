import requests
from bs4 import BeautifulSoup
import re
import os
import sys
import json
from datetime import datetime

if sys.stdout.encoding != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')

def extract_file_id(link):
    """ดึง file ID จาก Google Drive URL รูปแบบต่างๆ"""
    match = re.search(r'/(?:file/d/|d/)([a-zA-Z0-9_-]{25,})', link)
    if match:
        return match.group(1)
    match = re.search(r'id=([a-zA-Z0-9_-]{25,})', link)
    if match:
        return match.group(1)
    return None

def extract_year_from_category(category_name):
    """แยกปีจากชื่อหมวดหมู่"""
    if "ประจำปี" in category_name:
        year_match = re.search(r'ประจำปี(?:การศึกษา)?\s*(\d{4})', category_name)
        if year_match:
            return year_match.group(1)
    elif "วาระพิเศษประจำปี" in category_name or "วาระเวียนพิเศษประจำปี" in category_name:
        return category_name
    return category_name

def extract_meeting_date(text):
    """แยกวันที่จากข้อความ"""
    date_match = re.search(r'วันที่\s+(\d{1,2}\s+\w+\s+\d{4})', text)
    if date_match:
        return date_match.group(1)
    return None

def extract_meeting_topics(section):
    """แยกหัวข้อการประชุมแต่ละรอบออกจาก section"""
    topics = []
    
    print(f"  กำลังวิเคราะห์โครงสร้าง HTML...")
    
    potential_headers = []
    seen_texts = set()
    
    all_text_elements = section.find_all(string=re.compile(r'มติการประชุมคณะกรรมการสภาวิชาการ.*วันที่'))
    for text_elem in all_text_elements:
        if text_elem.parent:
            clean_text = text_elem.strip()
            if clean_text not in seen_texts:
                potential_headers.append({
                    'element': text_elem.parent,
                    'text': clean_text
                })
                seen_texts.add(clean_text)
    
    header_elements = section.find_all(['h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'div', 'p'])
    for elem in header_elements:
        text = elem.get_text(strip=True)
        if 'มติการประชุมคณะกรรมการสภาวิชาการ' in text and 'วันที่' in text:
            if text not in seen_texts:
                potential_headers.append({
                    'element': elem,
                    'text': text
                })
                seen_texts.add(text)
    
    print(f"  พบหัวข้อการประชุมที่เป็นไปได้: {len(potential_headers)} รายการ")
    
    if not potential_headers:
        print("  ไม่พบหัวข้อการประชุม ใช้วิธีรวมไฟล์ทั้งหมด")
        all_links = section.find_all('a', href=re.compile(r'drive\.google\.com'))
        if all_links:
            heading_tag = section.find(['h1', 'h2', 'h3', 'h4'])
            if heading_tag and heading_tag.get_text(strip=True):
                topic_name = heading_tag.get_text(strip=True)
            else:
                topic_name = section.get('id', 'unknown_section')
                
            topics.append({
                'name': topic_name,
                'links': all_links,
                'full_text': topic_name
            })
        return topics
    
    all_links = section.find_all('a', href=re.compile(r'drive\.google\.com'))
    print(f"  พบลิงก์ทั้งหมด: {len(all_links)} รายการ")
    
    if len(all_links) == 0:
        print("  ไม่พบลิงก์ Google Drive")
        return topics
    
    link_positions = []
    header_positions = []
    all_elements = list(section.descendants)
    
    for i, elem in enumerate(all_elements):
        if hasattr(elem, 'get') and elem.name == 'a' and elem.get('href'):
            if 'drive.google.com' in elem.get('href', ''):
                link_positions.append({
                    'position': i,
                    'element': elem
                })
        
        for header_info in potential_headers:
            if elem == header_info['element'] or (hasattr(elem, 'get_text') and header_info['text'] in elem.get_text()):
                header_positions.append({
                    'position': i,
                    'header_info': header_info
                })
                break
    
    unique_headers = {}
    for header_pos in header_positions:
        header_text = header_pos['header_info']['text']
        if header_text not in unique_headers or header_pos['position'] < unique_headers[header_text]['position']:
            unique_headers[header_text] = header_pos
    
    header_positions = list(unique_headers.values())
    header_positions.sort(key=lambda x: x['position'])
    
    meeting_counter = 1
    for i, header_pos in enumerate(header_positions):
        header_info = header_pos['header_info']
        header_position = header_pos['position']
        
        year_match = re.search(r'(\d{4})', header_info['text'])
        year = year_match.group(1) if year_match else "unknown"
        topic_name = f"{year}-{meeting_counter}"
        
        print(f"    หัวข้อที่ {i+1}: {topic_name}")
        
        next_header_position = header_positions[i + 1]['position'] if i + 1 < len(header_positions) else float('inf')
        
        topic_links = []
        for link_pos in link_positions:
            link_position = link_pos['position']
            if header_position <= link_position < next_header_position:
                topic_links.append(link_pos['element'])
        
        print(f"      พบลิงก์: {len(topic_links)} รายการ")
        
        if topic_links:
            unique_links = []
            seen_hrefs = set()
            for link in topic_links:
                href = link.get('href', '')
                if href and href not in seen_hrefs:
                    unique_links.append(link)
                    seen_hrefs.add(href)
            
            topics.append({
                'name': topic_name,
                'links': unique_links,
                'full_text': header_info['text']
            })
            meeting_counter += 1
    
    return topics

def generate_json_for_year(year_name, topics_data):
    """สร้างข้อมูล JSON สำหรับแต่ละปี"""
    
    print(f"  กำลังสร้าง JSON สำหรับปี {year_name}...")
    
    year_data = {
        "year": year_name,
        "generated_at": datetime.now().isoformat(),
        "total_meetings": len(topics_data),
        "total_files": sum(len(topic['links']) for topic in topics_data),
        "meetings": []
    }
    
    for idx, topic in enumerate(topics_data, 1):
        meeting_name = topic['name']
        meeting_full_text = topic.get('full_text', meeting_name)
        links = topic['links']
        
        print(f"    [{idx}/{len(topics_data)}] กำลังประมวลผลการประชุมครั้งที่ {meeting_name} ({len(links)} ไฟล์)...")
        
        meeting_date = extract_meeting_date(meeting_full_text)
        
        meeting_data = {
            "meeting_id": meeting_name,
            "meeting_number": idx,
            "meeting_title": meeting_full_text,
            "meeting_date": meeting_date,
            "file_count": len(links),
            "files": []
        }
        
        for file_idx, link_tag in enumerate(links, 1):
            link_url = link_tag.get('href', '')
            file_id = extract_file_id(link_url)
            
            # ใช้ข้อความจากลิงก์เป็นชื่อไฟล์ (สำหรับ metadata)
            filename = link_tag.get_text(strip=True) or f"เอกสาร {file_idx}"
            
            if file_id:
                file_data = {
                    "file_number": file_idx,
                    "file_id": file_id,
                    "filename": filename,  # ชื่อไฟล์สำหรับใช้เป็น metadata
                    "original_url": link_url,
                    "view_url": f"https://drive.google.com/file/d/{file_id}/view",
                    "download_url": f"https://drive.google.com/uc?export=download&id={file_id}",
                    "embed_url": f"https://drive.google.com/file/d/{file_id}/preview"
                }
                meeting_data["files"].append(file_data)
        
        year_data["meetings"].append(meeting_data)
    
    print(f"  สร้าง JSON สำเร็จ (ทั้งหมด {len(topics_data)} การประชุม)")
    
    return year_data

def scrape_and_save_json(url):
    """Scrape เว็บไซต์และบันทึก URL ลงไฟล์ JSON แยกตามปี"""
    print(f"เริ่มต้นกระบวนการ Scraping จาก: {url}")
    try:
        response = requests.get(url, timeout=15)
        response.raise_for_status()
        response.encoding = 'utf-8'
    except requests.exceptions.RequestException as e:
        print(f"ไม่สามารถเข้าถึง URL ได้: {e}")
        return

    soup = BeautifulSoup(response.text, 'html.parser')

    anchor_sections = soup.find_all(id=re.compile(r'^\d{13}-'))
    if not anchor_sections:
        print("ไม่พบโครงสร้างเว็บแบบ Anchor Link ที่คาดไว้")
        return

    print(f"พบทั้งหมด {len(anchor_sections)} หมวดหมู่")
    print("=" * 70)

    output_folder = "json_outputs"
    os.makedirs(output_folder, exist_ok=True)
    
    all_years_data = {
        "source_url": url,
        "scraped_at": datetime.now().isoformat(),
        "total_years": 0,
        "years": []
    }

    for section in anchor_sections:
        heading_tag = section.find(['h1', 'h2', 'h3', 'h4'])
        if heading_tag and heading_tag.get_text(strip=True):
            original_category_name = heading_tag.get_text(strip=True)
        else:
            original_category_name = section['id']

        category_name = extract_year_from_category(original_category_name)
        
        print(f"\nกำลังประมวลผลหมวดหมู่: {original_category_name}")
        print(f"   ไฟล์: {category_name}.json")
        
        topics = extract_meeting_topics(section)
        
        if not topics:
            print("  - ไม่พบหัวข้อการประชุมหรือลิงก์ Google Drive")
            continue

        print(f"  - พบ {len(topics)} หัวข้อการประชุม")
        
        year_data = generate_json_for_year(category_name, topics)
        
        safe_filename = category_name.replace('/', '_').replace('\\', '_')
        output_path = os.path.join(output_folder, f"{safe_filename}.json")
        
        try:
            with open(output_path, 'w', encoding='utf-8') as f:
                json.dump(year_data, f, ensure_ascii=False, indent=2)
            print(f"  บันทึกไฟล์สำเร็จ: {output_path}")
            
            all_years_data["years"].append(year_data)
            
        except Exception as e:
            print(f"  ไม่สามารถบันทึกไฟล์ได้: {e}")
    
    all_years_data["total_years"] = len(all_years_data["years"])
    all_output_path = os.path.join(output_folder, "all_years.json")
    
    try:
        with open(all_output_path, 'w', encoding='utf-8') as f:
            json.dump(all_years_data, f, ensure_ascii=False, indent=2)
        print(f"\nบันทึกไฟล์รวมสำเร็จ: {all_output_path}")
    except Exception as e:
        print(f"\nไม่สามารถบันทึกไฟล์รวมได้: {e}")

    print(f"\nเสร็จสิ้นกระบวนการทั้งหมด! ไฟล์ถูกบันทึกไว้ที่โฟลเดอร์ '{output_folder}'")
    print(f"สรุป: {all_years_data['total_years']} ปี, {sum(y['total_files'] for y in all_years_data['years'])} ไฟล์")

if __name__ == '__main__':
    target_url = 'https://office.kmitl.ac.th/oaq/academic/'
    scrape_and_save_json(target_url)
    print("\nเสร็จสิ้น!")