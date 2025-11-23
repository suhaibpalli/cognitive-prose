from typing import List
from app.agents.base import BaseAgent
from loguru import logger

class EditorAgent(BaseAgent):
    """
    Final editor that reads ALL chapters and fixes continuity glitches.
    """

    async def polish_book(self, chapters: List) -> List:
        """
        Fix cross-chapter continuity errors.
        """
        for i in range(len(chapters) - 1):
            current_chapter = chapters[i]
            next_chapter = chapters[i + 1]

            # Get the relevant content slices for inspection
            ending_excerpt = current_chapter.final_content[-500:] if hasattr(current_chapter.final_content, "__getitem__") else ""
            opening_excerpt = next_chapter.final_content[:500] if hasattr(next_chapter.final_content, "__getitem__") else ""

            prompt = f"""
You are a Book Editor fixing continuity between chapters.

**Chapter {i+1} ending:**
{ending_excerpt}

**Chapter {i+2} opening:**
{opening_excerpt}

**Task:**
1. Identify if Chapter {i+2} incorrectly resets location
2. If yes, rewrite the opening 2-3 paragraphs to smoothly continue from Chapter {i+1}
3. If no issues, output "NO_CHANGES_NEEDED"

**Output:**
Either the rewritten opening OR "NO_CHANGES_NEEDED"
"""

            response = await self.call_llm([{"role": "user", "content": prompt}])

            if response["content"].strip() != "NO_CHANGES_NEEDED":
                # Replace opening of next chapter with rewritten opening, keep everything after first 500 chars.
                new_opening = response["content"].strip()
                old_content = next_chapter.final_content
                next_chapter.final_content = new_opening + old_content[500:]
                logger.info(f"✏️ Polished Chapter {i+2} opening for continuity")

        return chapters
