import sqlite3

# Connect to database
conn = sqlite3.connect('data/cognitive_prose.db')
cursor = conn.cursor()

# Update chapters: copy draft to final, mark as APPROVED
cursor.execute("""
    UPDATE chapters 
    SET 
        status = 'APPROVED',
        final_content = draft_content
    WHERE 
        project_id = 1 
        AND draft_content IS NOT NULL
""")

# Commit changes
conn.commit()

# Verify
cursor.execute("""
    SELECT id, chapter_number, title, status, LENGTH(final_content) 
    FROM chapters 
    WHERE project_id = 1
    ORDER BY chapter_number
""")

print("📚 Updated Chapters:")
for row in cursor.fetchall():
    print(f"  Ch {row[1]}: {row[2]} - {row[3]} ({row[4]} chars)")

conn.close()
print("\n✅ Done! Now try compiling via web UI.")
