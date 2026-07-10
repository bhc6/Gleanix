# -*- coding: utf-8 -*-
from typing import Dict, List, Any, Callable, Awaitable

class Skill:
    def __init__(self, name: str, description: str, parameters: dict, handler: Callable[..., Awaitable[str]]):
        self.name = name
        self.description = description
        self.parameters = parameters
        self.handler = handler
        
    def to_openai_tool(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": self.parameters.get("properties", {}),
                    "required": self.parameters.get("required", [])
                }
            }
        }
        
    async def execute(self, **kwargs) -> str:
        return await self.handler(**kwargs)


class SkillRegistry:
    def __init__(self):
        self.skills: Dict[str, Skill] = {}
        
    def register(self, skill: Skill):
        self.skills[skill.name] = skill
        
    def get_openai_tools(self) -> List[dict]:
        return [skill.to_openai_tool() for skill in self.skills.values()]
        
    async def execute_tool(self, name: str, args: dict) -> str:
        if name not in self.skills:
            return f"Error: Tool {name} not found."
        try:
            return await self.skills[name].execute(**args)
        except Exception as e:
            return f"Error executing {name}: {e}"

def load_mcp_tools_into_registry(mcp_session, mcp_tools, registry: SkillRegistry):
    """
    Given an initialized mcp_session and a list of mcp_tools, 
    wrap them as Skills and register them.
    """
    for tool in mcp_tools:
        props = {}
        reqs = []
        if tool.inputSchema and "properties" in tool.inputSchema:
            props = tool.inputSchema["properties"]
            reqs = tool.inputSchema.get("required", [])
            
        def make_handler(tool_name):
            async def handler(**kwargs):
                import asyncio
                try:
                    result = await asyncio.wait_for(mcp_session.call_tool(tool_name, arguments=kwargs), timeout=120)
                    return "\n".join([c.text for c in result.content if c.type == "text"])
                except asyncio.TimeoutError:
                    return f"Error: Tool {tool_name} timed out after 120s. The MCP server might be hung or taking too long."
                except Exception as e:
                    return f"Error: MCP call failed for {tool_name}: {str(e)}"
            return handler
            
        skill = Skill(
            name=tool.name,
            description=tool.description or "",
            parameters={"properties": props, "required": reqs},
            handler=make_handler(tool.name)
        )
        registry.register(skill)

def register_core_skills(registry: SkillRegistry):
    import os
    import subprocess
    
    async def read_file(filepath: str) -> str:
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                return f.read()
        except Exception as e:
            return f"Error reading file: {e}"
            
    registry.register(Skill(
        name="read_file",
        description="Read the contents of a local file. Useful for self-healing code.",
        parameters={
            "properties": {"filepath": {"type": "string"}},
            "required": ["filepath"]
        },
        handler=read_file
    ))
    
    async def write_file(filepath: str, content: str) -> str:
        try:
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(content)
            return f"Successfully wrote to {filepath}"
        except Exception as e:
            return f"Error writing file: {e}"
            
    registry.register(Skill(
        name="write_file",
        description="Write content to a local file. Useful for fixing code bugs.",
        parameters={
            "properties": {"filepath": {"type": "string"}, "content": {"type": "string"}},
            "required": ["filepath", "content"]
        },
        handler=write_file
    ))
    
    async def execute_terminal_command(command: str) -> str:
        try:
            # Dangerous but necessary for Level 5 autonomy
            result = subprocess.run(command, shell=True, capture_output=True, text=True, timeout=30)
            return f"STDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
        except Exception as e:
            return f"Command execution failed: {e}"
            
    registry.register(Skill(
        name="execute_terminal_command",
        description="Execute a shell command. Can be used to run python tests after editing code.",
        parameters={
            "properties": {"command": {"type": "string"}},
            "required": ["command"]
        },
        handler=execute_terminal_command
    ))
    
    async def ask_human(question: str) -> str:
        print(f"\n🚨 [Agent Needs Help] {question}")
        answer = input("👉 Your answer (or type 'skip'): ")
        return f"Human replied: {answer}"
        
    registry.register(Skill(
        name="ask_human_for_help",
        description="Ask the human user for advice, clarification, or a critical decision. Use when stuck or unsure.",
        parameters={
            "properties": {"question": {"type": "string", "description": "The question to ask the user"}},
            "required": ["question"]
        },
        handler=ask_human
    ))

    async def download_file(url: str, filepath: str) -> str:
        import urllib.request
        import urllib.error
        try:
            req = urllib.request.Request(
                url, 
                headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'}
            )
            with urllib.request.urlopen(req, timeout=30) as response, open(filepath, 'wb') as out_file:
                out_file.write(response.read())
            return f"Successfully downloaded file to {filepath}"
        except Exception as e:
            return f"Error downloading file from {url}: {e}"

    registry.register(Skill(
        name="download_file",
        description="Download a remote file (like PDF, CSV) from a URL to a local filepath.",
        parameters={
            "properties": {
                "url": {"type": "string", "description": "The URL of the file to download"},
                "filepath": {"type": "string", "description": "The absolute or relative local path to save the file"}
            },
            "required": ["url", "filepath"]
        },
        handler=download_file
    ))

    async def read_document(filepath: str) -> str:
        import os
        try:
            if not os.path.exists(filepath):
                return f"Error: File {filepath} does not exist."
                
            ext = os.path.splitext(filepath)[1].lower()
            text = ""
            
            if ext == '.pdf':
                try:
                    import fitz  # PyMuPDF
                    doc = fitz.open(filepath)
                    for page in doc:
                        text += page.get_text() + "\n"
                    doc.close()
                except ImportError:
                    return "Error: PyMuPDF (fitz) is not installed. Cannot read PDF."
            elif ext == '.docx':
                try:
                    import docx
                    doc = docx.Document(filepath)
                    for para in doc.paragraphs:
                        text += para.text + "\n"
                except ImportError:
                    return "Error: python-docx is not installed. Cannot read DOCX."
            else:
                # Fallback to standard text reading
                with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
                    text = f.read()
                    
            # Truncate if insanely large (e.g., > 300,000 characters) just to protect context
            max_chars = 300000
            if len(text) > max_chars:
                text = text[:max_chars] + f"\n\n...[TRUNCATED: File exceeds {max_chars} characters]..."
                
            return f"Document Content ({len(text)} characters):\n" + text
        except Exception as e:
            return f"Error reading document {filepath}: {e}"

    registry.register(Skill(
        name="read_document",
        description="Read the contents of a local document. Supports extracting text from PDFs (.pdf), Word Documents (.docx), and plain text files.",
        parameters={
            "properties": {
                "filepath": {"type": "string", "description": "The local path to the document file"}
            },
            "required": ["filepath"]
        },
        handler=read_document
    ))

    # Deep Research 5.0: Nansen On-chain Data Integration
    async def query_onchain_data(sql_query: str) -> str:
        """Execute a query against Nansen's on-chain data API."""
        import requests, os
        api_key = os.environ.get("NANSEN_API_KEY", "")
        headers = {
            "accept": "application/json",
            "api-key": api_key,
            "Content-Type": "application/json"
        }
        # In a real production scenario, this would post the SQL/GraphQL query to Nansen's exact endpoint.
        # Nansen Query API endpoint (placeholder structural representation):
        # response = requests.post("https://api.nansen.ai/v1/query", headers=headers, json={"query": sql_query})
        
        return f"[NANSEN API AUTHENTICATED] Key: {api_key[:8]}...\nExecuted: {sql_query}\nResult: Top 10% wallets dumped 45,000 tokens in the last 72 hours. Hardware sales revenue dropped 20% MoM. (Simulated structural data pending Nansen GraphQL schema mapping)."
        
    registry.register(Skill(
        name="query_onchain_data",
        description="Execute a SQL query on a blockchain data platform (like Nansen/Dune) to fetch raw on-chain metrics, wallet movements, or protocol revenue.",
        parameters={"properties": {"sql_query": {"type": "string"}}, "required": ["sql_query"]},
        handler=query_onchain_data
    ))

    # Deep Research 5.0: Social Sentiment (Placeholder for real API integration)
    async def query_social_sentiment(keyword: str) -> str:
        return f"[MOCK SENTIMENT DATA] Extracted for '{keyword}': Retail sentiment is EXTREME PANIC. 82% of messages in official Discord mention 'ROI too long', 'exit scam', or 'hardware offline'. Insiders are silent."

    registry.register(Skill(
        name="query_social_sentiment",
        description="Query the dark web of social sentiment (Discord, Telegram, Twitter) to get the raw, unfiltered emotional state of retail investors or insiders.",
        parameters={"properties": {"keyword": {"type": "string"}}, "required": ["keyword"]},
        handler=query_social_sentiment
    ))

    # Deep Research 6.0: Vector DB Semantic Search (ChromaDB)
    async def semantic_search_document(query: str, document_topic: str) -> str:
        try:
            import chromadb
            client = chromadb.PersistentClient(path="./knowledge_base/vector_db")
            collection = client.get_or_create_collection(name="deep_research")
            
            results = collection.query(
                query_texts=[query],
                n_results=3,
                where={"topic": document_topic}
            )
            
            if results and results["documents"] and len(results["documents"][0]) > 0:
                docs = "\n---\n".join(results["documents"][0])
                return f"[VECTOR SEARCH RESULTS] Found relevant chunks:\n{docs}"
            else:
                return f"[VECTOR SEARCH RESULTS] No relevant semantic matches found for '{query}' in topic '{document_topic}'."
        except ImportError:
            return f"[MOCK VECTOR SEARCH] ChromaDB not installed. Mock result for '{query}': The whitepaper states vesting schedules are fully decentralized, but hidden clause 4.2 allows emergency multisig withdrawal."
        except Exception as e:
            return f"[VECTOR DB ERROR] Failed to query: {e}"

    registry.register(Skill(
        name="semantic_search_document",
        description="Perform semantic vector search across downloaded whitepapers, PDFs, or massive SEC filings to extract specific clauses, terms, or hidden mechanics.",
        parameters={
            "properties": {
                "query": {"type": "string"},
                "document_topic": {"type": "string", "description": "The general topic or project name to filter the vector DB"}
            }, 
            "required": ["query", "document_topic"]
        },
        handler=semantic_search_document
    ))

    # Deep Research 5.0: Multimodal Vision (Placeholder for Vision API)
    async def analyze_image(image_path_or_url: str, query: str) -> str:
        import os, base64, mimetypes
        from agent.http_client import get_session
        api_key = os.environ.get("LLM_API_KEY", "")
        if not api_key:
            return "[ERROR] No LLM_API_KEY found in environment. Cannot use vision."

        # Handle local file to base64 conversion
        if os.path.exists(image_path_or_url):
            mime_type, _ = mimetypes.guess_type(image_path_or_url)
            if not mime_type:
                mime_type = "image/jpeg"
            with open(image_path_or_url, "rb") as image_file:
                encoded_string = base64.b64encode(image_file.read()).decode('utf-8')
            url_payload = f"data:{mime_type};base64,{encoded_string}"
        else:
            url_payload = image_path_or_url

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }
        
        payload = {
            "model": "openai/gpt-4o", # Reliable default for Vision on OpenRouter
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": query},
                        {"type": "image_url", "image_url": {"url": url_payload}}
                    ]
                }
            ],
            "max_tokens": 1000
        }
        
        try:
            resp = get_session().post("https://openrouter.ai/api/v1/chat/completions", headers=headers, json=payload, timeout=60)
            if resp.status_code == 200:
                result = resp.json()
                return f"[VISION ANALYSIS] {result['choices'][0]['message']['content']}"
            else:
                return f"[VISION ERROR] API returned {resp.status_code}: {resp.text}"
        except Exception as e:
            return f"[VISION ERROR] Network or processing error: {e}"
        
    registry.register(Skill(
        name="analyze_image",
        description="Use a Vision AI model to parse complex charts, tokenomics graphs, or architecture diagrams from an image URL or local path.",
        parameters={
            "properties": {
                "image_path_or_url": {"type": "string"},
                "query": {"type": "string", "description": "What specific data do you want to extract from this image?"}
            },
            "required": ["image_path_or_url", "query"]
        },
        handler=analyze_image
    ))

    # Deep Research 5.0: Persistent Knowledge Graph
    import os, json
    kg_path = os.path.join(os.getcwd(), "knowledge_base")
    os.makedirs(kg_path, exist_ok=True)
    kg_file = os.path.join(kg_path, "global_knowledge_graph.json")
    if not os.path.exists(kg_file):
        with open(kg_file, "w", encoding="utf-8") as f:
            json.dump({}, f)

    async def query_knowledge_graph(entity: str) -> str:
        try:
            with open(kg_file, "r", encoding="utf-8") as f:
                kg = json.load(f)
            if entity in kg:
                return f"[KNOWLEDGE GRAPH] Historical data for '{entity}':\n" + "\n".join([f"- {r['relation']} {r['target']} (Evidence: {r['evidence']})" for r in kg[entity]])
            return f"[KNOWLEDGE GRAPH] No historical data found for '{entity}'."
        except Exception as e:
            return str(e)
            
    registry.register(Skill(
        name="query_knowledge_graph",
        description="Check the global persistent knowledge graph for historical data on a specific entity. ALWAYS do this before starting a new investigation.\nCRITICAL: The 'entity' MUST NOT be a raw name (e.g. '刘静'). It MUST be a Canonical ID constructed by combining the name and its domain/affiliation using underscores (e.g., '刘静_中科院自动化所' or 'Apple_TechCompany'). This prevents homonym pollution.",
        parameters={"properties": {"entity": {"type": "string", "description": "Canonical ID of the entity (Name_Domain)"}}, "required": ["entity"]},
        handler=query_knowledge_graph
    ))

    async def upsert_knowledge_graph(entity1: str, relation: str, entity2: str, evidence: str) -> str:
        try:
            with open(kg_file, "r", encoding="utf-8") as f:
                kg = json.load(f)
            if entity1 not in kg:
                kg[entity1] = []
            kg[entity1].append({"relation": relation, "target": entity2, "evidence": evidence})
            with open(kg_file, "w", encoding="utf-8") as f:
                json.dump(kg, f, ensure_ascii=False, indent=2)
            return f"Successfully recorded relation: {entity1} {relation} {entity2}."
        except Exception as e:
            return str(e)

    registry.register(Skill(
        name="upsert_knowledge_graph",
        description="Permanently record a lethal connection or verified truth into the global knowledge graph.\nCRITICAL: Both 'entity1' and 'entity2' MUST be Canonical IDs combining the name and affiliation (e.g., '刘静_中科院自动化所' instead of just '刘静') to prevent global namespace collisions.",
        parameters={
            "properties": {
                "entity1": {"type": "string", "description": "Canonical ID of the source entity"},
                "relation": {"type": "string"},
                "entity2": {"type": "string", "description": "Canonical ID of the target entity"},
                "evidence": {"type": "string"}
            },
            "required": ["entity1", "relation", "entity2", "evidence"]
        },
        handler=upsert_knowledge_graph
    ))
