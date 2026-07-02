# -*- coding: utf-8 -*-
"""
Gleanix - Global Configuration
"""
import os
from pathlib import Path

# ============================================================
# Paths
# ============================================================
PROJECT_ROOT = Path(__file__).parent.resolve()
DATA_DIR = PROJECT_ROOT / "data"
DASHBOARD_DIR = PROJECT_ROOT / "dashboard"
DB_PATH = DATA_DIR / "gleanix.db"
JSON_OUTPUT = DATA_DIR / "professors.json"
CSV_OUTPUT = DATA_DIR / "professors.csv"

# Ensure data directory exists
DATA_DIR.mkdir(exist_ok=True)

# ============================================================
# API Keys
# ============================================================
BRAVE_SEARCH_API_KEY = os.environ.get(
    "BRAVE_SEARCH_API_KEY",
    "BSAVZKmtU5fyuD6C0AR2gHnCXkw1KGD"
)

# ============================================================
# HTTP Settings
# ============================================================
REQUEST_DELAY_MIN = 1.0       # Minimum delay between requests (seconds)
REQUEST_DELAY_MAX = 3.0       # Maximum delay between requests (seconds)
REQUEST_TIMEOUT = 15           # HTTP timeout (seconds)
MAX_RETRIES = 3                # Max retry attempts for failed requests
USER_AGENT_ROTATE = True       # Rotate User-Agent headers

# ============================================================
# Scholar API Settings
# ============================================================
OPENALEX_EMAIL = "gleanix@example.com"  # For OpenAlex polite pool
SEMANTIC_SCHOLAR_DELAY = 3.5           # ~100 req / 5 min
SCHOLAR_RECENT_YEARS = 5               # Fetch papers from last N years
SCHOLAR_MAX_PAPERS = 20                # Max recent papers to fetch per professor

# ============================================================
# Brave Search Settings
# ============================================================
BRAVE_SEARCH_ENDPOINT = "https://api.search.brave.com/res/v1/web/search"
BRAVE_SEARCH_DELAY = 1.0  # Delay between Brave API calls
BRAVE_RESULTS_PER_QUERY = 10

# ============================================================
# AI Relevance Keywords (Tiered)
# ============================================================
AI_KEYWORDS_HIGH = [
    # Chinese
    "人工智能", "机器学习", "深度学习", "神经网络", "大语言模型", "大模型",
    "计算机视觉", "自然语言处理", "强化学习", "生成式AI", "生成式人工智能",
    "多模态", "预训练模型", "基础模型", "对话系统", "智能体", "AI Agent",
    "扩散模型", "图神经网络", "联邦学习", "自监督学习", "表示学习",
    "具身智能", "世界模型", "视觉语言模型", "文本生成", "图像生成",
    # English
    "artificial intelligence", "machine learning", "deep learning",
    "neural network", "large language model", "LLM", "GPT", "transformer",
    "computer vision", "natural language processing", "NLP",
    "reinforcement learning", "generative AI", "diffusion model",
    "multimodal", "foundation model", "self-supervised learning",
    "graph neural network", "GNN", "federated learning",
    "representation learning", "embodied AI", "world model",
    "vision-language model", "VLM", "RLHF", "alignment",
]

AI_KEYWORDS_MED = [
    # Chinese
    "数据挖掘", "知识图谱", "推荐系统", "语音识别", "语音合成",
    "图像处理", "图像分割", "目标检测", "模式识别", "智能系统",
    "机器人学", "自动驾驶", "智能控制", "人机交互", "情感计算",
    "医学影像", "生物信息", "智能优化", "进化计算", "群体智能",
    "对抗学习", "迁移学习", "元学习", "小样本学习", "因果推理",
    "可解释AI", "AI安全", "可信AI", "智能教育", "智慧医疗",
    # English
    "data mining", "knowledge graph", "recommender system",
    "speech recognition", "object detection", "image segmentation",
    "pattern recognition", "robotics", "autonomous driving",
    "human-computer interaction", "HCI", "affective computing",
    "medical imaging", "bioinformatics", "transfer learning",
    "meta-learning", "few-shot learning", "causal inference",
    "explainable AI", "XAI", "AI safety", "trustworthy AI",
    "adversarial learning", "evolutionary computation",
]

AI_KEYWORDS_LOW = [
    # Chinese
    "优化算法", "统计学习", "信号处理", "控制理论", "信息论",
    "运筹学", "博弈论", "复杂网络", "社交网络", "信息检索",
    "软件工程", "分布式系统", "高性能计算", "并行计算",
    "网络安全", "密码学", "区块链", "物联网", "边缘计算",
    "云计算", "数据库", "计算机图形学", "可视化",
    # English
    "optimization", "statistical learning", "signal processing",
    "control theory", "information theory", "operations research",
    "game theory", "complex network", "information retrieval",
    "software engineering", "distributed systems", "HPC",
    "cybersecurity", "cryptography", "blockchain", "IoT",
    "edge computing", "cloud computing", "database",
    "computer graphics", "visualization",
]

# ============================================================
# Target Universities & Departments
# ============================================================
TARGETS = {
    "tsinghua": {
        "name": "清华大学",
        "name_en": "Tsinghua University",
        "departments": [
            {
                "name": "计算机科学与技术系",
                "url": "https://www.cs.tsinghua.edu.cn",
                "faculty_url": "https://www.cs.tsinghua.edu.cn/szzk/jzgml.htm",
            },
            {
                "name": "自动化系",
                "url": "https://www.au.tsinghua.edu.cn",
                "faculty_url": "https://www.au.tsinghua.edu.cn/szdw/jsdw.htm",
            },
            {
                "name": "电子工程系",
                "url": "https://www.ee.tsinghua.edu.cn",
                "faculty_url": "https://www.ee.tsinghua.edu.cn",  # Navigate from homepage
            },
            {
                "name": "交叉信息研究院",
                "url": "https://iiis.tsinghua.edu.cn",
                "faculty_url": "https://iiis.tsinghua.edu.cn/list-renyuanduiwu.html",
            },
            {
                "name": "人工智能学院",
                "url": "https://ai.tsinghua.edu.cn",
                "faculty_url": "https://ai.tsinghua.edu.cn",  # Newer site
            },
            {
                "name": "软件学院",
                "url": "https://www.thss.tsinghua.edu.cn",
                "faculty_url": "https://www.thss.tsinghua.edu.cn/szdw/jsml.htm",
            },
            {
                "name": "数学科学系",
                "url": "https://math.tsinghua.edu.cn",
                "faculty_url": "https://math.tsinghua.edu.cn/szdw/js.htm",
            },
        ],
    },
    "pku": {
        "name": "北京大学",
        "name_en": "Peking University",
        "departments": [
            {
                "name": "计算机学院",
                "url": "https://cs.pku.edu.cn",
                "faculty_url": "https://cs.pku.edu.cn/szdw/jyxll/amz/ALL.htm",
            },
            {
                "name": "智能学院",
                "url": "https://www.cis.pku.edu.cn",
                "faculty_url": "https://www.cis.pku.edu.cn/szdw/zzjs.htm",
            },
            {
                "name": "人工智能研究院",
                "url": "https://www.ai.pku.edu.cn",
                "faculty_url": "https://www.ai.pku.edu.cn",
            },
            {
                "name": "数学科学学院",
                "url": "https://www.math.pku.edu.cn",
                "faculty_url": "https://www.math.pku.edu.cn",
            },
        ],
    },
    "ucas": {
        "name": "中国科学院大学",
        "name_en": "UCAS / CAS",
        "departments": [
            {
                "name": "计算技术研究所",
                "url": "https://www.ict.ac.cn",
                "faculty_url": "https://www.ict.ac.cn/xkdw/kyry/",
            },
            {
                "name": "自动化研究所",
                "url": "https://www.ia.cas.cn",
                "faculty_url": "https://www.ia.cas.cn/rcdw/yjry_zghjgc/",
            },
            {
                "name": "人工智能学院",
                "url": "https://ai.ucas.ac.cn",
                "faculty_url": "https://ai.ucas.ac.cn",
            },
            {
                "name": "信息工程研究所",
                "url": "http://www.iie.cas.cn",
                "faculty_url": "http://www.iie.cas.cn/yjsjy_101173/dsyd/",
            },
        ],
    },
    "bupt": {
        "name": "北京邮电大学",
        "name_en": "BUPT",
        "departments": [
            {
                "name": "计算机学院",
                "url": "https://scs.bupt.edu.cn",
                "faculty_url": "https://scs.bupt.edu.cn/szdw/jsml.htm",
            },
            {
                "name": "人工智能学院",
                "url": "https://ai.bupt.edu.cn",
                "faculty_url": "https://ai.bupt.edu.cn/szdw/szyl.htm",
            },
            {
                "name": "信息与通信工程学院",
                "url": "https://sice.bupt.edu.cn",
                "faculty_url": "https://sice.bupt.edu.cn",
            },
        ],
    },
}
