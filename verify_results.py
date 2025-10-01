# ใช้ตรวจสอบว่า ocr ถูกต้องไหม

#!/usr/bin/env python3
import os
import time
from pathlib import Path

def verify_ocr_results(output_folder="ocr_output"):
    """ตรวจสอบผลลัพธ์การ OCR อย่างละเอียด"""
    
    print(f"🔍 กำลังตรวจสอบผลลัพธ์ในโฟลเดอร์: {output_folder}")
    print("=" * 60)
    
    if not os.path.exists(output_folder):
        print(f"❌ ไม่พบโฟลเดอร์: {output_folder}")
        return
    
    stats = {
        'total_txt_files': 0,
        'error_files': 0,
        'empty_files': 0,
        'small_files': 0,  # < 100 characters
        'normal_files': 0,
        'large_files': 0,  # > 10KB
        'total_size': 0,
        'folders': 0
    }
    
    recent_files = []  # เก็บไฟล์ที่สร้างล่าสุด
    sample_files = []  # ตัวอย่างไฟล์สำหรับตรวจ
    
    current_time = time.time()
    
    print("📂 กำลังสแกนไฟล์...")
    for root, dirs, files in os.walk(output_folder):
        if files:  # มีไฟล์ในโฟลเดอร์
            stats['folders'] += 1
        
        for file in files:
            if not file.endswith('.txt'):
                continue
                
            file_path = os.path.join(root, file)
            stats['total_txt_files'] += 1
            
            try:
                # ตรวจสอบขนาดไฟล์
                file_size = os.path.getsize(file_path)
                stats['total_size'] += file_size
                
                # ตรวจสอบเวลาสร้างไฟล์
                file_time = os.path.getmtime(file_path)
                hours_ago = (current_time - file_time) / 3600
                
                if hours_ago < 1:  # สร้างใน 1 ชั่วโมงที่แล้ว
                    recent_files.append((file, hours_ago, file_size))
                
                # จัดหมวดหมู่ตามขนาด
                if "_ERROR" in file:
                    stats['error_files'] += 1
                elif file_size == 0:
                    stats['empty_files'] += 1
                elif file_size < 100:
                    stats['small_files'] += 1
                elif file_size > 10240:  # > 10KB
                    stats['large_files'] += 1
                    if len(sample_files) < 5:  # เก็บไฟล์ใหญ่มาดู
                        sample_files.append((file_path, file_size))
                else:
                    stats['normal_files'] += 1
                    if len(sample_files) < 10:  # เก็บไฟล์ปกติมาดู
                        sample_files.append((file_path, file_size))
                        
            except Exception as e:
                print(f"⚠️  ไม่สามารถอ่านไฟล์: {file} - {e}")
    
    # แสดงสถิติ
    print(f"\n📊 สถิติรวม:")
    print(f"  📁 จำนวนโฟลเดอร์: {stats['folders']}")
    print(f"  📄 ไฟล์ .txt ทั้งหมด: {stats['total_txt_files']}")
    print(f"  ❌ ไฟล์ error: {stats['error_files']}")
    print(f"  📦 ขนาดรวม: {stats['total_size'] / (1024*1024):.1f} MB")
    
    print(f"\n📏 การแจกแจงตามขนาด:")
    print(f"  🔴 ไฟล์ว่าง (0 bytes): {stats['empty_files']}")
    print(f"  🟡 ไฟล์เล็ก (<100 bytes): {stats['small_files']}")
    print(f"  🟢 ไฟล์ปกติ: {stats['normal_files']}")
    print(f"  🔵 ไฟล์ใหญ่ (>10KB): {stats['large_files']}")
    
    # ไฟล์ล่าสุด
    if recent_files:
        print(f"\n⏰ ไฟล์ที่สร้างล่าสุด (ใน 1 ชั่วโมง):")
        recent_files.sort(key=lambda x: x[1])  # เรียงตามเวลา
        for file, hours_ago, size in recent_files[:10]:
            minutes_ago = hours_ago * 60
            print(f"  📝 {file} ({size} bytes, {minutes_ago:.0f} นาทีที่แล้ว)")
    
    # ตรวจสอบเนื้อหาไฟล์ตัวอย่าง
    print(f"\n🔎 ตรวจสอบเนื้อหาตัวอย่าง:")
    for file_path, file_size in sample_files[:3]:
        print(f"\n📄 ไฟล์: {os.path.basename(file_path)} ({file_size} bytes)")
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read(500)  # อ่านแค่ 500 ตัวอักษรแรก
                print("   เนื้อหา:")
                print("   " + "-" * 40)
                for line in content.split('\n')[:8]:  # แสดง 8 บรรทัดแรก
                    print(f"   {line}")
                if len(content) >= 500:
                    print("   ... (ตัดทอน)")
        except Exception as e:
            print(f"   ❌ อ่านไฟล์ไม่ได้: {e}")
    
    # คำแนะนำ
    print(f"\n💡 การวิเคราะห์:")
    if stats['small_files'] > stats['total_txt_files'] * 0.3:
        print("  ⚠️  มีไฟล์เล็กจำนวนมาก อาจมีปัญหาการ OCR")
    
    if stats['empty_files'] > 0:
        print("  ⚠️  มีไฟล์ว่าง ควรตรวจสอบสาเหตุ")
    
    if len(recent_files) > 100:
        print("  ✅ มีไฟล์สร้างใหม่จำนวนมาก การ OCR น่าจะทำงาน")
    elif len(recent_files) < 10:
        print("  🤔 ไฟล์สร้างใหม่น้อย อาจใช้ผลลัพธ์เก่าเป็นหลัก")
    
    avg_size = stats['total_size'] / max(stats['total_txt_files'], 1)
    if avg_size < 200:
        print(f"  ⚠️  ขนาดเฉลี่ย {avg_size:.0f} bytes ต่อไฟล์ ค่อนข้างเล็ก")
    else:
        print(f"  ✅ ขนาดเฉลี่ย {avg_size:.0f} bytes ต่อไฟล์ ดูปกติ")

def check_source_vs_output(source_folder="downloads_old", output_folder="ocr_output"):
    """เปรียบเทียบไฟล์ต้นฉบับกับผลลัพธ์"""
    print(f"\n🔄 เปรียบเทียบ {source_folder} vs {output_folder}")
    print("=" * 60)
    
    # นับไฟล์ต้นฉบับ
    source_files = []
    for root, dirs, files in os.walk(source_folder):
        for file in files:
            if file.lower().endswith(('.pdf', '.png', '.jpg', '.jpeg')):
                relative_path = os.path.relpath(os.path.join(root, file), source_folder)
                source_files.append(relative_path)
    
    # นับไฟล์ output
    output_files = []
    missing_files = []
    
    for source_file in source_files:
        file_name = Path(source_file).stem
        expected_output = os.path.join(output_folder, os.path.dirname(source_file), f"{file_name}.txt")
        
        if os.path.exists(expected_output):
            output_files.append(expected_output)
        else:
            missing_files.append(source_file)
    
    print(f"📊 เปรียบเทียบ:")
    print(f"  📁 ไฟล์ต้นฉบับ: {len(source_files)}")
    print(f"  📄 ไฟล์ output: {len(output_files)}")
    print(f"  ❓ ไฟล์ที่หายไป: {len(missing_files)}")
    
    completion_rate = (len(output_files) / max(len(source_files), 1)) * 100
    print(f"  ✅ อัตราความสมบูรณ์: {completion_rate:.1f}%")
    
    if missing_files and len(missing_files) < 20:
        print(f"\n❓ ไฟล์ที่ยังไม่ได้ OCR:")
        for missing in missing_files[:10]:
            print(f"  📋 {missing}")
        if len(missing_files) > 10:
            print(f"  ... และอีก {len(missing_files)-10} ไฟล์")

def main():
    print("🔍 เครื่องมือตรวจสอบผลลัพธ์ OCR")
    print("=" * 60)
    
    # ตรวจสอบผลลัพธ์
    verify_ocr_results("ocr_output")
    
    # เปรียบเทียบกับไฟล์ต้นฉบับ
    check_source_vs_output("downloads_old", "ocr_output")
    
    print(f"\n✨ การตรวจสอบเสร็จสิ้น")

if __name__ == "__main__":
    main()