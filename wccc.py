import requests
from bs4 import BeautifulSoup
import re
import gdown
import urllib.parse
import os
import sys

if sys.stdout.encoding != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')

def extract_file_id(link):
    """ดึง file ID จาก Google Drive URL รูปแบบต่างๆ"""
    # Pattern รองรับ /d/..., /file/d/..., id=... ที่มีความยาว ID มาตรฐาน
    match = re.search(r'/(?:file/d/|d/)([a-zA-Z0-9_-]{25,})', link)
    if match:
        return match.group(1)
    match = re.search(r'id=([a-zA-Z0-9_-]{25,})', link)
    if match:
        return match.group(1)
    return None

def get_real_filename(session, file_id):
    """ดึงชื่อไฟล์จริงจาก Google Drive โดยไม่ดาวน์โหลดไฟล์เต็ม"""
    url = f"https://drive.google.com/uc?export=download&id={file_id}"
    try:
        response = session.get(url, stream=True, timeout=10)
        response.raise_for_status()
        cd = response.headers.get('Content-Disposition')

        if not cd:
            return f"{file_id}.file" # fallback filename

        # รองรับ filename*... (RFC 2231) สำหรับภาษาไทย
        match = re.search(r"filename\*\s*=\s*UTF-8''(.+)", cd)
        if match:
            return urllib.parse.unquote(match.group(1))

        # รองรับ filename="..."
        match = re.search(r'filename="(.+?)"', cd)
        if match:
            try:
                # พยายามถอดรหัสจาก iso-8859-1 เป็น utf-8
                return match.group(1).encode('iso-8859-1').decode('utf-8')
            except (UnicodeDecodeError, UnicodeEncodeError):
                 return match.group(1)

    except requests.exceptions.RequestException as e:
        print(f"    - ❌ ไม่สามารถเชื่อมต่อเพื่อดึงชื่อไฟล์ได้: {e}")
    return f"{file_id}.file"

def sanitize_filename(filename):
    """ทำความสะอาดชื่อไฟล์ให้ปลอดภัยสำหรับทุก OS"""
    filename = urllib.parse.unquote(filename).split('?')[0].split('#')[0]
    invalid_chars = '<>:"/\\|?*'
    for char in invalid_chars:
        filename = filename.replace(char, '_')
    # ป้องกันชื่อไฟล์ยาวเกินไป
    return filename.strip()[:200]

def extract_year_from_category(category_name):
    """แยกปีจากชื่อหมวดหมู่และสร้างโฟลเดอร์ใหม่"""
    # ตัดคำนำหน้า "ประจำปี" ออก และเก็บแค่ปี
    if "ประจำปี" in category_name:
        # หา pattern "ประจำปี 2568" หรือ "ประจำปีการศึกษา 2568"
        year_match = re.search(r'ประจำปี(?:การศึกษา)?\s*(\d{4})', category_name)
        if year_match:
            return year_match.group(1)
    
    # กรณีพิเศษ: วาระพิเศษประจำปี, วาระเวียนพิเศษประจำปี
    elif "วาระพิเศษประจำปี" in category_name or "วาระเวียนพิเศษประจำปี" in category_name:
        # เก็บชื่อเดิมไว้
        return category_name
    
    # กรณีอื่นๆ ใช้ชื่อเดิม
    return category_name

def extract_meeting_number_and_year(meeting_text):
    """แยกครั้งที่และปีจากหัวข้อการประชุม - รูปแบบ YYYY-X"""
    print(f"    🔍 กำลังแปลง: {meeting_text}")
    
    # หาปีจาก meeting_text  
    year_match = re.search(r'(\d{4})', meeting_text)
    year = year_match.group(1) if year_match else "unknown"
    
    # หาครั้งที่ - ถ้าเจอใน text ให้ใช้
    meeting_match = re.search(r'ครั้งที่\s*(\d+)', meeting_text)
    if meeting_match:
        meeting_number = meeting_match.group(1)
        result = f"{year}-{meeting_number}"
        print(f"    ✅ พบครั้งที่ในข้อความ: {result}")
        return result
    
    # ถ้าไม่เจอครั้งที่ ใช้การนับลำดับ (จะต้องส่งค่า counter เพิ่ม)
    # สำหรับตอนนี้ให้ return ชื่อเดิม แล้วจะปรับใน main function
    print(f"    ⚠️  ไม่พบครั้งที่ในข้อความ ใช้ชื่อเดิม")
    return sanitize_filename(meeting_text)

def save_debug_info(section, category_name, topics):
    """บันทึกข้อมูล debug และ URL ลงไฟล์"""
    debug_folder = os.path.join("downloads", "debug")
    os.makedirs(debug_folder, exist_ok=True)
    
    # บันทึก HTML structure
    debug_file = os.path.join(debug_folder, f"{category_name}_structure.html")
    try:
        with open(debug_file, 'w', encoding='utf-8') as f:
            f.write(str(section.prettify()))
        print(f"  📝 บันทึก HTML structure ไว้ที่: {debug_file}")
    except Exception as e:
        print(f"  ⚠️  ไม่สามารถบันทึกไฟล์ debug HTML ได้: {e}")
    
    # บันทึก URL links
    url_file = os.path.join(debug_folder, f"{category_name}_urls.txt")
    try:
        with open(url_file, 'w', encoding='utf-8') as f:
            f.write(f"=== URLs สำหรับ {category_name} ===\n\n")
            for topic in topics:
                f.write(f"หัวข้อ: {topic['name']}\n")
                f.write("-" * 50 + "\n")
                for i, link in enumerate(topic['links'], 1):
                    url = link.get('href', '')
                    link_text = link.get_text(strip=True)
                    f.write(f"{i}. {link_text}\n")
                    f.write(f"   URL: {url}\n")
                    file_id = extract_file_id(url)
                    if file_id:
                        f.write(f"   File ID: {file_id}\n")
                    f.write("\n")
                f.write("\n" + "="*70 + "\n\n")
        print(f"  📝 บันทึก URLs ไว้ที่: {url_file}")
    except Exception as e:
        print(f"  ⚠️  ไม่สามารถบันทึกไฟล์ URLs ได้: {e}")

def extract_meeting_topics(section):
    """แยกหัวข้อการประชุมแต่ละรอบออกจาก section - เวอร์ชันปรับปรุง"""
    topics = []
    
    print(f"  🔍 กำลังวิเคราะห์โครงสร้าง HTML...")
    
    # ค้นหาหัวข้อการประชุมทั้งหมดใน section
    potential_headers = []
    seen_texts = set()
    
    # วิธีที่ 1: หาจาก text ที่มี "มติการประชุมคณะกรรมการสภาวิชาการ"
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
    
    # วิธีที่ 2: หาจาก h1-h6 หรือ div ที่มี class หรือ style ที่เป็น header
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
    
    # วิธีที่ 3: หาจาก span หรือ element อื่นๆ
    other_elements = section.find_all(['span', 'strong', 'b'])
    for elem in other_elements:
        text = elem.get_text(strip=True)
        if 'มติการประชุมคณะกรรมการสภาวิชาการ' in text and 'วันที่' in text:
            if text not in seen_texts:
                potential_headers.append({
                    'element': elem,
                    'text': text
                })
                seen_texts.add(text)
    
    print(f"  📋 พบหัวข้อการประชุมที่เป็นไปได้: {len(potential_headers)} รายการ")
    
    if not potential_headers:
        print("  ⚠️  ไม่พบหัวข้อการประชุม ใช้วิธีรวมไฟล์ทั้งหมด")
        all_links = section.find_all('a', href=re.compile(r'drive\.google\.com'))
        if all_links:
            heading_tag = section.find(['h1', 'h2', 'h3', 'h4'])
            if heading_tag and heading_tag.get_text(strip=True):
                topic_name = extract_meeting_number_and_year(heading_tag.get_text(strip=True))
            else:
                topic_name = section.get('id', 'unknown_section')
                
            topics.append({
                'name': topic_name,
                'links': all_links
            })
        return topics
    
    # เรียงลำดับ headers ตามตำแหน่งใน HTML
    def get_element_position(header_info):
        """หาตำแหน่งของ element ใน DOM tree"""
        element = header_info['element']
        position = 0
        for elem in section.find_all():
            if elem == element:
                return position
            position += 1
        return position
    
    potential_headers.sort(key=get_element_position)
    
    # **วิธีใหม่: การแยกลิงก์ที่แม่นยำขึ้น**
    all_links = section.find_all('a', href=re.compile(r'drive\.google\.com'))
    print(f"  🔗 พบลิงก์ทั้งหมด: {len(all_links)} รายการ")
    
    if len(all_links) == 0:
        print("  ⚠️  ไม่พบลิงก์ Google Drive")
        return topics
    
    # หาตำแหน่งของลิงก์แต่ละอันและหัวข้อแต่ละอัน
    link_positions = []
    header_positions = []
    
    # สร้างรายการตำแหน่งทั้งหมดใน section
    all_elements = list(section.descendants)
    
    for i, elem in enumerate(all_elements):
        # เก็บตำแหน่งของลิงก์
        if hasattr(elem, 'get') and elem.name == 'a' and elem.get('href'):
            if 'drive.google.com' in elem.get('href', ''):
                link_positions.append({
                    'position': i,
                    'element': elem
                })
        
        # เก็บตำแหน่งของหัวข้อ
        for header_info in potential_headers:
            if elem == header_info['element'] or (hasattr(elem, 'get_text') and header_info['text'] in elem.get_text()):
                header_positions.append({
                    'position': i,
                    'header_info': header_info
                })
                break
    
    # ลบหัวข้อที่ซ้ำ (เก็บตำแหน่งแรกสุด)
    unique_headers = {}
    for header_pos in header_positions:
        header_text = header_pos['header_info']['text']
        if header_text not in unique_headers or header_pos['position'] < unique_headers[header_text]['position']:
            unique_headers[header_text] = header_pos
    
    header_positions = list(unique_headers.values())
    header_positions.sort(key=lambda x: x['position'])
    
    print(f"  📍 ตำแหน่งหัวข้อ: {len(header_positions)} หัวข้อ")
    print(f"  📍 ตำแหน่งลิงก์: {len(link_positions)} ลิงก์")
    
    # แจกลิงก์ให้กับหัวข้อตามตำแหน่งใน HTML
    meeting_counter = 1  # เริ่มนับจาก 1
    for i, header_pos in enumerate(header_positions):
        header_info = header_pos['header_info']
        header_position = header_pos['position']
        
        # สร้างชื่อโฟลเดอร์แบบใหม่: ปี-ครั้งที่
        year_match = re.search(r'(\d{4})', header_info['text'])
        year = year_match.group(1) if year_match else "unknown"
        topic_name = f"{year}-{meeting_counter}"
        
        print(f"    📁 หัวข้อที่ {i+1}: {topic_name} (จากข้อความ: {header_info['text'][:50]}...)")
        
        # หาตำแหน่งของหัวข้อถัดไป
        next_header_position = header_positions[i + 1]['position'] if i + 1 < len(header_positions) else float('inf')
        
        # เลือกลิงก์ที่อยู่ระหว่างหัวข้อปัจจุบันและหัวข้อถัดไป
        topic_links = []
        for link_pos in link_positions:
            link_position = link_pos['position']
            if header_position <= link_position < next_header_position:
                topic_links.append(link_pos['element'])
        
        print(f"      🔗 พบลิงก์: {len(topic_links)} รายการ (ตำแหน่ง {header_position} ถึง {next_header_position})")
        
        if topic_links:
            # ลบลิงก์ที่ซ้ำ
            unique_links = []
            seen_hrefs = set()
            for link in topic_links:
                href = link.get('href', '')
                if href and href not in seen_hrefs:
                    unique_links.append(link)
                    seen_hrefs.add(href)
            
            topics.append({
                'name': topic_name,
                'links': unique_links
            })
            meeting_counter += 1  # เพิ่มครั้งที่เมื่อพบลิงก์
        else:
            print(f"      ⚠️  ไม่พบลิงก์สำหรับหัวข้อนี้")
    
    # ตรวจสอบว่ามีลิงก์ที่ไม่ได้ถูกจับคู่ไหม
    assigned_links = sum(len(topic['links']) for topic in topics)
    if assigned_links < len(all_links):
        unassigned_count = len(all_links) - assigned_links
        print(f"  ⚠️  มีลิงก์ {unassigned_count} รายการที่ไม่ได้ถูกจับคู่กับหัวข้อใด")
        
        # สร้างหัวข้อพิเศษสำหรับลิงก์ที่เหลือ
        assigned_href = set()
        for topic in topics:
            for link in topic['links']:
                assigned_href.add(link.get('href', ''))
        
        unassigned_links = [link for link in all_links if link.get('href', '') not in assigned_href]
        
        if unassigned_links:
            topics.append({
                'name': 'เอกสารเพิ่มเติม',
                'links': unassigned_links
            })
            print(f"    📁 สร้างหัวข้อ 'เอกสารเพิ่มเติม': {len(unassigned_links)} ลิงก์")
    
    return topics

# --- ฟังก์ชันหลัก ---

def scrape_and_download_by_category(url):
    """
    Scrape เว็บไซต์ตามโครงสร้าง Anchor Link, สร้างโฟลเดอร์ตามโครงสร้างใหม่,
    และดาวน์โหลดไฟล์ Google Drive ที่พบลงในโฟลเดอร์ที่เหมาะสม
    """
    print(f"🚀 เริ่มต้นกระบวนการ Scraping จาก: {url}")
    try:
        response = requests.get(url, timeout=15)
        response.raise_for_status()
        response.encoding = 'utf-8'
    except requests.exceptions.RequestException as e:
        print(f"❌ ไม่สามารถเข้าถึง URL ได้: {e}")
        return

    soup = BeautifulSoup(response.text, 'html.parser')
    session = requests.Session()

    anchor_sections = soup.find_all(id=re.compile(r'^\d{13}-'))
    if not anchor_sections:
        print("🟡 ไม่พบโครงสร้างเว็บแบบ Anchor Link ที่คาดไว้ อาจต้องปรับแก้โค้ด")
        return

    print(f"🔍 พบทั้งหมด {len(anchor_sections)} หมวดหมู่")
    print("=" * 70)

    for section in anchor_sections:
        heading_tag = section.find(['h1', 'h2', 'h3', 'h4'])
        if heading_tag and heading_tag.get_text(strip=True):
            original_category_name = heading_tag.get_text(strip=True)
        else:
            original_category_name = section['id']

        # แปลงชื่อหมวดหมู่ตามกฎใหม่
        category_name = extract_year_from_category(original_category_name)
        
        print(f"\n📁 กำลังประมวลผลหมวดหมู่: {original_category_name}")
        print(f"   ➜ โฟลเดอร์ใหม่: {category_name}")

        # สร้างโฟลเดอร์หลักสำหรับปี
        year_folder = os.path.join("downloads", category_name)
        os.makedirs(year_folder, exist_ok=True)
        
        # แยกหัวข้อการประชุมแต่ละรอบ
        topics = extract_meeting_topics(section)
        
        if not topics:
            print("  - ไม่พบหัวข้อการประชุมหรือลิงก์ Google Drive ในหมวดหมู่นี้")
            continue

        print(f"  - พบ {len(topics)} หัวข้อการประชุม")
        
        # บันทึกข้อมูล debug และ URL
        save_debug_info(section, category_name, topics)
        
        # หากไม่เจอหัวข้อให้ลองใช้วิธีแยกตามลำดับ
        if not topics:
            print("  🔄 ลองใช้วิธีแยกตามลำดับลิงก์...")
            all_links = section.find_all('a', href=re.compile(r'drive\.google\.com'))
            if all_links:
                # แยกลิงก์เป็นกลุ่มๆ (สมมติว่าแต่ละการประชุมมี 15-25 ลิงก์)
                links_per_meeting = 20  # ปรับตัวเลขนี้ตามจริง
                year = re.search(r'(\d{4})', category_name)
                year_suffix = year.group(1) if year else "unknown"
                
                for i in range(0, len(all_links), links_per_meeting):
                    meeting_links = all_links[i:i+links_per_meeting]
                    meeting_number = (i // links_per_meeting) + 1
                    topic_name = f"{meeting_number}-{year_suffix}"
                    topics.append({
                        'name': topic_name,
                        'links': meeting_links
                    })
                    print(f"    📁 สร้างกลุ่ม: {topic_name} ({len(meeting_links)} ไฟล์)")

        print(f"  - สุดท้ายได้ {len(topics)} หัวข้อการประชุม")

        for topic_idx, topic in enumerate(topics, 1):
            topic_name = topic['name']
            topic_links = topic['links']
            
            print(f"\n  📂 [{topic_idx}/{len(topics)}] กำลังประมวลผลหัวข้อ: {topic_name}")
            
            # สร้างโฟลเดอร์สำหรับหัวข้อการประชุม
            topic_folder = os.path.join(year_folder, topic_name)
            os.makedirs(topic_folder, exist_ok=True)
            
            if not topic_links:
                print("    - ไม่พบลิงก์ Google Drive ในหัวข้อนี้")
                continue

            print(f"    - พบ {len(topic_links)} ลิงก์")

            for i, link_tag in enumerate(topic_links, 1):
                link_url = link_tag['href']
                file_id = extract_file_id(link_url)
                
                if file_id:
                    print(f"      [{i}/{len(topic_links)}] กำลังประมวลผล File ID: {file_id}")
                    
                    filename = get_real_filename(session, file_id)
                    sanitized_filename = sanitize_filename(filename)
                    filepath = os.path.join(topic_folder, sanitized_filename)

                    if os.path.exists(filepath):
                        print(f"      - 🟡 ไฟล์มีอยู่แล้ว ข้ามการดาวน์โหลด: {sanitized_filename}")
                        continue

                    print(f"      - ⬇️  กำลังดาวน์โหลด: {sanitized_filename}")
                    try:
                        # สร้างลิงก์สำหรับดาวน์โหลดโดยตรงเพื่อเลี่ยง UserWarning
                        download_url = f"https://drive.google.com/uc?id={file_id}"
                        
                        # ส่งลิงก์ที่ถูกต้องให้ gdown
                        gdown.download(download_url, filepath, quiet=True)
                        
                        print(f"      - ✅ ดาวน์โหลดสำเร็จ")
                    except Exception as e:
                        print(f"      - ❌ ดาวน์โหลดไม่สำเร็จ: {sanitized_filename}")
                        print(f"        ข้อผิดพลาด: {e}")
                else:
                    print(f"      - ❗️ ไม่พบ File ID ที่ถูกต้องในลิงก์: {link_url}")

# --- จุดเริ่มต้นการทำงานของโปรแกรม ---
if __name__ == '__main__':
    target_url = 'https://office.kmitl.ac.th/oaq/academic/'
    scrape_and_download_by_category(target_url)
    print("\n🎉🎉🎉 เสร็จสิ้นกระบวนการทั้งหมด! 🎉🎉🎉")