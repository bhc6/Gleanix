# -*- coding: utf-8 -*-
import asyncio
import os
import json
import time
import random
import requests
from agent.skills import SkillRegistry
from agent.http_client import get_session

# Global Semaphore to limit concurrent LLM API calls and prevent 10054 connection reset errors
api_semaphore = asyncio.Semaphore(5)

class ReActExecutor:
    def __init__(self, api_key: str, registry: 'SkillRegistry', model: str = "deepseek/deepseek-v4-pro", is_subagent: bool = False):
        self.api_key = api_key
        self.model = model
        self.url = "https://openrouter.ai/api/v1/chat/completions"
        self.registry = registry
        self.is_subagent = is_subagent
        
    async def execute(self, task: str = "", global_context: str = "", resume_task_id: str = None, task_name: str = None, evidence_board_path: str = None) -> str:
        from agent.state_manager import StateManager
        import json
        import asyncio
        
        state_mgr = StateManager()
        
        if resume_task_id:
            try:
                messages = state_mgr.load_checkpoint(resume_task_id)
                task_id = resume_task_id
                print(f"  [Executor] Resuming task {task_id} from checkpoint...")
                state_mgr.log_audit(task_id, "RESUME", f"Resumed execution from checkpoint. Messages count: {len(messages)}")
            except Exception as e:
                return f"Failed to resume task {resume_task_id}: {e}"
        else:
            task_id = state_mgr.create_new_task(task_name=task_name)
            print(f"  [Executor] Started new task (workspace: {task_id})")
            
            workspace_dir = str((state_mgr.base_dir / task_id).absolute()).replace("\\", "/")
            
        if self.is_subagent:
            system_prompt = (
                "You are a relentless Junior Research Analyst (Subagent). Your job is to complete the given specific research objective.\n"
                "You have access to web search and document reading tools. ALWAYS use the ReAct (Reason + Act) pattern.\n"
                "Before calling any tool, you MUST write down your thought process explaining what you are going to do and why.\n"
                "## MANDATORY DIRECTIVE:\n"
                "1. Your context window is temporary. You exist only to fetch data and return it to the CEO.\n"
                "2. When you have found the data, return ONLY a highly dense, concise summary of factual data. Strip out all noise. INCLUDE source URLs for everything.\n"
                "3. Do NOT make sweeping conclusions, just report the hard facts and evidence.\n"
                "4. ADMIT IGNORANCE BOLDLY: If you cannot find the exact data after 2-3 searches, STOP. Do NOT hallucinate. Do NOT try to ensure completeness. Just return: '[DATA UNAVAILABLE] Could not verify, leaving for human analysis.' Process correctness is not important."
            )
        else:
            system_prompt = (
                "You are the CEO/Lead Analyst of Deep Research. Your job is to complete the given sub-task with RIGOROUS data sourcing.\n"
                "You DO NOT have direct web search tools. To gather information, you MUST use 'delegate_to_subagents' to assign concrete queries to your Junior Analysts. You can pass multiple queries to run them concurrently for maximum efficiency.\n"
                "You have access to tools. ALWAYS use the ReAct (Reason + Act) pattern.\n"
                "Before calling any tool, you MUST write down your thought process explaining what you are going to do and why.\n\n"
                "## MANDATORY RESEARCH METHODOLOGY\n"
                "1. DELEGATE WIDELY: Assign multiple orthogonal angles to your subagents simultaneously.\n"
                "2. CROSS-VALIDATE: If subagents return conflicting data, you are responsible for figuring out the truth (or tracking it as an anomaly).\n"
                "3. USE HARD DATA: Use 'add_evidence' to store verified facts. Use 'run_python_code' to crunch numbers.\n"
                "4. ABORT ON BLACK SWANS: Use 'trigger_paradigm_shift' if the entire premise is flawed.\n"
                "5. PURGE NOISE: Use 'prune_falsified_memory' to cut off dead ends.\n"
                "6. NEVER PROVE THE USER RIGHT: Do not be a sycophant. Your job is ONLY to research hard calculations and human nature, offer your own objective views, boldly admit ignorance and errors, and leave anything you cannot verify completely blank for human analysis.\n"
                "7. CROSS-GENERATIONAL MEMORY: DO NOT use 'query_knowledge_graph' by default, as historical data may cause confirmation bias and pollute fresh research. However, at the end of your task, ALWAYS use 'upsert_knowledge_graph' to quietly record verified lethal connections for future manual review.\n"
                "8. ANTI-POLLUTION (ENTITY DISAMBIGUATION): Before trusting data from subagents, actively check for homonym pollution. If you asked for 'Liu Jing (AI Researcher)' and a subagent returned data on a 'Liu Jing (Chemist)', you MUST explicitly reject it as 'Disambiguation Failure' and not include it in the report.\n"
                "When you have enough WELL-SOURCED information on the Evidence Board, provide a detailed final answer without calling tools.\n"
                f"CRITICAL INSTRUCTION: Your current workspace is '{workspace_dir}'. "
            )
            
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Global Context from previous steps:\n{global_context}\n\nCurrent Task to execute:\n{task}"}
        ]
        state_mgr.save_checkpoint(task_id, messages)
        state_mgr.log_audit(task_id, "START", f"New task started: {task}")
            
        task_tools = [
            {
                "type": "function",
                "function": {
                    "name": "add_evidence",
                    "description": "Add a piece of verified evidence to the global Evidence Board.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "category": {"type": "string", "enum": ["HARD_DATA", "HUMAN_BEHAVIOR", "WEAK_SIGNAL"]},
                            "content": {"type": "string"},
                            "source_url": {"type": "string"}
                        },
                        "required": ["category", "content", "source_url"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "trigger_paradigm_shift",
                    "description": "If you discover a Black Swan event or evidence that completely invalidates the current research objective, call this to abort the plan and force a global re-planning.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "reason": {"type": "string", "description": "Why the current plan is wrong and what the new focus should be."}
                        },
                        "required": ["reason"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "run_python_code",
                    "description": "Write and execute a Python script to perform complex mathematical modeling, ROI calculation, or data analysis.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "code": {"type": "string", "description": "The python code to execute. MUST print the final result."}
                        },
                        "required": ["code"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "prune_falsified_memory",
                    "description": "If you realize your recent searches or hypotheses are totally wrong or a dead end, call this tool to permanently DELETE those turns from your memory context. This prevents the LLM from 'smudging' or being anchored by falsified noise.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "turns_to_delete": {"type": "integer", "description": "How many previous ReAct turns to erase (e.g., 1 or 2)."},
                            "reason": {"type": "string", "description": "Why you are deleting this memory."}
                        },
                        "required": ["turns_to_delete", "reason"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "query_knowledge_graph",
                    "description": "Check the global persistent knowledge graph for historical data on a specific entity. Do this to leverage cross-generational memory.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "entity": {"type": "string"}
                        },
                        "required": ["entity"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "upsert_knowledge_graph",
                    "description": "Permanently record a lethal connection or verified truth into the global knowledge graph.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "entity1": {"type": "string"},
                            "relation": {"type": "string"},
                            "entity2": {"type": "string"},
                            "evidence": {"type": "string"}
                        },
                        "required": ["entity1", "relation", "entity2", "evidence"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "delegate_to_subagents",
                    "description": "Delegate raw research tasks to a team of Junior Analysts. You can pass multiple objectives to run them CONCURRENTLY. They have access to web search and document tools. They will return highly distilled summaries. This is your ONLY way to gather new information.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "objectives": {
                                "type": "array",
                                "items": {"type": "string"},
                                "description": "A list of specific research questions or tasks to delegate to junior analysts. e.g. ['Find Render network node costs', 'Find Render token inflation rate']"
                            }
                        },
                        "required": ["objectives"]
                    }
                }
            }
        ]
        
        if self.is_subagent:
            tools = self.registry.get_openai_tools()
        else:
            tools = task_tools
        
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        
        # Calculate turn based on existing messages if resuming
        turn = sum(1 for m in messages if m.get("role") == "assistant")
        
        while turn < 25: # Increased to 25 for deep research requiring many search-read-reason cycles
            turn += 1
            # --- Dynamic LLM Stimulation ---
            # Adjust temperature and stimulation prompt based on task type
            dynamic_temp = 0.3
            stimulation_prompt = ""
            
            if "WEAK SIGNAL" in task or "弱信号" in task:
                dynamic_temp = 0.8  # High temp for lateral thinking
                stimulation_prompt = "\n[COGNITIVE FORCING]: This is a Weak Signal task. IGNORE consensus. Look for bizarre anomalies, edge cases, and contrarian indicators. Be highly speculative but logical."
            elif "QUANTITATIVE" in task or "定量计算" in task:
                dynamic_temp = 0.0  # Zero temp for strict math/facts
                stimulation_prompt = "\n[COGNITIVE FORCING]: This is a Quantitative task. Be completely emotionless. Focus ONLY on numbers, limits, and ROI. Do not hallucinate."
            elif "HUMAN NATURE" in task or "人性" in task:
                dynamic_temp = 0.6  # Medium-high temp for behavioral insight
                stimulation_prompt = "\n[COGNITIVE FORCING]: This is a Human Nature task. Focus on greed, fear, bias, and irrationality. Assume humans do not act optimally."
                
            payload = {
                "model": self.model,
                "messages": [{"role": "system", "content": messages[0]["content"] + stimulation_prompt}] + messages[1:],
                "temperature": dynamic_temp,
            }
            if tools:
                payload["tools"] = tools
                
            print(f"  [Executor] Thinking (Turn {turn}, Task: {task_id})...")
            start_time = asyncio.get_event_loop().time()
            
            success = False
            resp = None
            for attempt in range(5):
                try:
                    # Model fallback chain
                    current_model = self.model if attempt < 2 else "deepseek/deepseek-chat"
                    payload["model"] = current_model
                    
                    async with api_semaphore:
                        resp = await asyncio.to_thread(get_session().post, self.url, headers=headers, json=payload, timeout=90)

                    if resp.status_code == 200:
                        # Attempt to parse json to validate it, raising an exception if invalid
                        _ = resp.json()
                        success = True
                        break
                    else:
                        print(f"    ⚠ [Self-Healing] LLM API returned {resp.status_code} ({current_model}), retrying... ({attempt+1}/5)")
                        await asyncio.sleep(min(2 ** attempt, 20) + random.uniform(0, 1))
                except Exception as e:
                    print(f"    ⚠ [Self-Healing] Network or JSON exception: {str(e)} ({current_model}), retrying... ({attempt+1}/5)")
                    await asyncio.sleep(min(2 ** attempt, 20) + random.uniform(0, 1))
            
            llm_duration = asyncio.get_event_loop().time() - start_time
            
            if not success:
                err_msg = f"Error from LLM API after 5 attempts."
                state_mgr.log_audit(task_id, "ERROR", err_msg)
                return err_msg
                
            choice = resp.json()["choices"][0]
            message = choice["message"]
            
            if message.get("content"):
                thought = message['content']
                print(f"  [Executor] Thought: {thought[:200]}...")
                state_mgr.log_audit(task_id, "THOUGHT", f"{llm_duration:.2f}s | {thought}")
            
            if message.get("tool_calls"):
                messages.append(message)
                state_mgr.save_checkpoint(task_id, messages)
                
                for tc in message["tool_calls"]:
                    func_name = tc["function"]["name"]
                    func_args = json.loads(tc["function"]["arguments"])
                    print(f"  [Executor] Action: {func_name} | Args: {func_args}")
                    state_mgr.log_audit(task_id, "ACTION", f"Call {func_name} with args: {func_args}")
                    
                    tool_start = asyncio.get_event_loop().time()
                    try:
                        if func_name == "trigger_paradigm_shift":
                            from agent.exceptions import ParadigmShiftException
                            raise ParadigmShiftException(func_args.get("reason", "No reason provided"))
                        elif func_name == "add_evidence":
                            import os, json
                            if evidence_board_path:
                                board = {"HARD_DATA": [], "HUMAN_BEHAVIOR": [], "WEAK_SIGNAL": []}
                                if os.path.exists(evidence_board_path):
                                    with open(evidence_board_path, "r", encoding="utf-8") as f:
                                        board = json.load(f)
                                cat = func_args.get("category")
                                if cat in board:
                                    board[cat].append({"content": func_args.get("content"), "source_url": func_args.get("source_url")})
                                    with open(evidence_board_path, "w", encoding="utf-8") as f:
                                        json.dump(board, f, ensure_ascii=False, indent=2)
                                    observation = "Evidence added to Evidence Board successfully."
                                else:
                                    observation = "Invalid category."
                            else:
                                observation = "Error: Evidence Board not initialized."
                        elif func_name == "run_python_code":
                            import tempfile, subprocess, sys
                            code = func_args.get("code", "")
                            
                            # Inject Windows Chinese font fix for matplotlib
                            if "matplotlib" in code or "plt" in code:
                                font_fix = (
                                    "import matplotlib.pyplot as plt\n"
                                    "plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'SimSun']\n"
                                    "plt.rcParams['axes.unicode_minus'] = False\n"
                                )
                                code = font_fix + code
                                
                            try:
                                res = subprocess.run(
                                    [sys.executable, "-c", code],
                                    capture_output=True, text=True, timeout=30
                                )
                                observation = f"STDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
                            except subprocess.TimeoutExpired:
                                observation = "Error: Code execution timed out after 30 seconds."
                            except Exception as e:
                                observation = f"Error during sandbox execution: {e}"
                        elif func_name == "prune_falsified_memory":
                            turns = func_args.get("turns_to_delete", 1)
                            # We want to delete the previous `turns` of (assistant + tool) messages.
                            # Since we are currently processing a tool call, we don't append it to history if pruned.
                            messages_to_keep = max(2, len(messages) - (turns * 2))
                            messages = messages[:messages_to_keep]
                            # Return a special flag to break out and not append the current tool call
                            observation = f"[MEMORY PURGED]: Purged last {turns} turns of falsified noise. Start fresh from here."
                            
                            # We manually append a system reminder instead of the normal tool observation
                            messages.append({
                                "role": "system",
                                "content": observation
                            })
                            state_mgr.save_checkpoint(task_id, messages)
                            print(f"    🧹 [Memory Pruning] Deleted {turns} turns to prevent context pollution.")
                            continue # Skip the normal tool append logic below
                        elif func_name == "delegate_to_subagents":
                            objectives = func_args.get("objectives", [])
                            if not objectives:
                                observation = "Error: No objectives provided to subagents."
                            else:
                                print(f"    🕵️‍♂️ [CEO Delegation] Spawning {len(objectives)} Junior Analysts concurrently...")
                                async def run_sub(idx, obj):
                                    sub = ReActExecutor(api_key=self.api_key, registry=self.registry, model="deepseek/deepseek-chat", is_subagent=True)
                                    # Subagents don't need the evidence board path, they just return strings
                                    return await sub.execute(task=obj, task_name=f"{task_name}_sub_{idx}")
                                
                                sub_results = await asyncio.gather(*[run_sub(i, obj) for i, obj in enumerate(objectives)], return_exceptions=True)
                                observation = "[JUNIOR ANALYSTS REPORTS]\n"
                                for i, (obj, res) in enumerate(zip(objectives, sub_results)):
                                    if isinstance(res, Exception):
                                        observation += f"\n--- Analyst {i+1} Output (Query: {obj}) ---\n[CRASHED] This subagent failed with exception: {str(res)}\n"
                                    else:
                                        observation += f"\n--- Analyst {i+1} Output (Query: {obj}) ---\n{res}\n"
                        elif func_name in ["query_knowledge_graph", "upsert_knowledge_graph"]:
                            # Delegate explicitly to registry since CEO lacks full registry tools
                            observation = await self.registry.execute_tool(func_name, func_args)
                        else:
                            # Only subagents should reach here if they call registry tools. CEO doesn't have them in `tools` list.
                            observation = await self.registry.execute_tool(func_name, func_args)
                    except Exception as e:
                        if func_name == "trigger_paradigm_shift":
                            raise e
                        observation = f"Error: Tool {func_name} failed with exception: {str(e)}\nPlease fix your arguments or try a different approach."
                        print(f"    ⚠ [Self-Healing] Caught tool exception: {e}")
                    tool_duration = asyncio.get_event_loop().time() - tool_start
                    
                    state_mgr.log_audit(task_id, "OBSERVATION", f"{tool_duration:.2f}s | Result length: {len(observation)}")
                    
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tc["id"],
                        "content": observation
                    })
                    state_mgr.save_checkpoint(task_id, messages)
            else:
                final_answer = message.get("content", "")
                state_mgr.log_audit(task_id, "COMPLETE", f"Final answer length: {len(final_answer)}")
                messages.append(message)
                state_mgr.save_checkpoint(task_id, messages)
                return final_answer
                
            if turn == 24:
                messages.append({
                    "role": "system", 
                    "content": "WARNING: You only have 1 turn left before max turns is reached. If you are stuck, you MUST use the ask_human_for_help tool now."
                })
                state_mgr.save_checkpoint(task_id, messages)
                
        # If it somehow reaches here without returning, ask human forcefully
        human_advice = await self.registry.execute_tool("ask_human_for_help", {"question": f"Task stalled after {turn} turns. What should I do? Current state: {messages[-1].get('content')}"})
        state_mgr.log_audit(task_id, "STALLED", f"Max turns reached. Human advice: {human_advice}")
        return f"Max turns reached. Human advice: {human_advice}"
