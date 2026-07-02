// ==========================================================================
// Gleanix Web Dashboard Logic
// ==========================================================================

// Global state
let professors = [];
let filteredProfessors = [];
let currentFilters = {
    search: '',
    university: 'all',
    relevance: 'all'
};
let currentView = 'grid'; // 'grid' or 'table'
let currentSort = 'relevance_desc';

// Demo Data fallback (8 high-quality items)
const DEMO_DATA = [
    {
        id: "tsinghua_cs_001",
        name: "唐杰",
        name_en: "Jie Tang",
        university: "清华大学",
        department: "计算机科学与技术系",
        title: "教授",
        research_areas: ["数据挖掘", "大语言模型", "社交网络", "知识图谱"],
        email: "jietang@tsinghua.edu.cn",
        homepage_url: "http://keg.cs.tsinghua.edu.cn/jietang/",
        profile_url: "https://www.cs.tsinghua.edu.cn/info/1083/1025.htm",
        bio: "清华大学计算机系教授，主要研究方向为数据挖掘、社交网络和知识图谱。",
        ai_relevance_score: 95,
        scholar: {
            source: "openalex",
            h_index: 82,
            citation_count: 32000,
            paper_count: 350,
            recent_papers: [
                { title: "ChatGLM: An Alternative Open-Source Chat Model", year: 2024, citations: 280, venue: "arXiv" },
                { title: "CogVLM: Visual Expert for Large Language Models", year: 2023, citations: 190, venue: "arXiv" },
                { title: "GLM-130B: An Open Bilingual Pre-trained Model", year: 2022, citations: 450, venue: "ICLR" }
            ],
            interests: ["Data Mining", "Social Networks", "Large Language Models"]
        },
        social: [
            { platform: "wechat", title: "唐杰团队发布多模态理解新成果CogVLM", url: "https://mp.weixin.qq.com/s/demo1", description: "详细解读CogVLM模型的架构及表现。" },
            { platform: "bilibili", title: "清华大学唐杰教授谈大模型的研究现状与未来", url: "https://www.bilibili.com/video/BVdemo1", description: "长篇报告：从GLM到ChatGLM的发展路线。" }
        ]
    },
    {
        id: "tsinghua_cs_002",
        name: "朱军",
        name_en: "Jun Zhu",
        university: "清华大学",
        department: "计算机科学与技术系",
        title: "教授",
        research_areas: ["机器学习", "贝叶斯方法", "生成模型", "深度学习"],
        email: "dcszj@tsinghua.edu.cn",
        homepage_url: "http://ml.cs.tsinghua.edu.cn/~jun/",
        profile_url: "https://www.cs.tsinghua.edu.cn/info/1083/1026.htm",
        bio: "清华大学计算机系教授，人能智能研究院副院长，主要研究机器学习基础理论及算法。",
        ai_relevance_score: 96,
        scholar: {
            source: "openalex",
            h_index: 78,
            citation_count: 28000,
            paper_count: 310,
            recent_papers: [
                { title: "Analysing Diffusion Models for Image Synthesis", year: 2024, citations: 120, venue: "CVPR" },
                { title: "Bayesian Deep Learning: A Survey", year: 2023, citations: 210, venue: "IEEE TPAMI" }
            ],
            interests: ["Machine Learning", "Bayesian Methods", "Generative Models"]
        },
        social: [
            { platform: "wechat", title: "朱军团队提出新型扩散模型生成加速算法", url: "https://mp.weixin.qq.com/s/demo2", description: "仅需几步即可生成高质量图像。" }
        ]
    },
    {
        id: "pku_cs_001",
        name: "董豪",
        name_en: "Hao Dong",
        university: "北京大学",
        department: "计算机学院",
        title: "助理教授",
        research_areas: ["具身智能", "强化学习", "计算机视觉", "三维视觉"],
        email: "hao.dong@pku.edu.cn",
        homepage_url: "https://zsdonghao.github.io/",
        profile_url: "https://cs.pku.edu.cn/info/1054/1210.htm",
        bio: "北京大学计算机学院助理教授，HyperCollab实验室负责人，主要研究具身智能和强化学习。",
        ai_relevance_score: 90,
        scholar: {
            source: "openalex",
            h_index: 28,
            citation_count: 4200,
            paper_count: 65,
            recent_papers: [
                { title: "TensorLayer 3.0: Deep Learning with Reinforcement Learning", year: 2024, citations: 40, venue: "SoftwareX" },
                { title: "Embodied AI in Open-World Environments", year: 2023, citations: 85, venue: "NeurIPS" }
            ],
            interests: ["Embodied AI", "Reinforcement Learning", "Computer Vision"]
        },
        social: [
            { platform: "wechat", title: "北大董豪团队：机器人具身智能操作最新研究", url: "https://mp.weixin.qq.com/s/demo3", description: "在物理世界中完成复杂的物体操作任务。" },
            { platform: "bilibili", title: "北京大学董豪：三维具身智能与交互", url: "https://www.bilibili.com/video/BVdemo2", description: "学术研讨会分享。" }
        ]
    },
    {
        id: "pku_intel_001",
        name: "王立威",
        name_en: "Liwei Wang",
        university: "北京大学",
        department: "智能学院",
        title: "教授",
        research_areas: ["机器学习", "深度学习理论", "AI医疗"],
        email: "wanglw@pku.edu.cn",
        homepage_url: "http://www.cis.pku.edu.cn/info/1085/1336.htm",
        profile_url: "https://www.cis.pku.edu.cn/info/1085/1336.htm",
        bio: "北京大学智能学院教授，主要从事机器学习理论研究，是该领域的知名学者。",
        ai_relevance_score: 88,
        scholar: {
            source: "openalex",
            h_index: 52,
            citation_count: 11000,
            paper_count: 180,
            recent_papers: [
                { title: "On the Generalization of Deep Neural Networks", year: 2023, citations: 95, venue: "COLT" },
                { title: "AI-based Pathology Image Analysis", year: 2022, citations: 70, venue: "MICCAI" }
            ],
            interests: ["Machine Learning Theory", "Generalization", "AI Medicine"]
        },
        social: [
            { platform: "wechat", title: "北大王立威：关于深度学习泛化理论的最新思考", url: "https://mp.weixin.qq.com/s/demo4", description: "分享深度学习基础理论的瓶颈与突破口。" }
        ]
    },
    {
        id: "ucas_ict_001",
        name: "陈益强",
        name_en: "Yiqiang Chen",
        university: "中国科学院大学",
        department: "计算技术研究所",
        title: "研究员",
        research_areas: ["联邦学习", "普适计算", "人机交互"],
        email: "yqchen@ict.ac.cn",
        homepage_url: "http://ucas.people.ac.cn/~yqchen",
        profile_url: "http://sourcedb.ict.cas.cn/cn/jzg/200910/t20091022_2588364.html",
        bio: "中科院计算所研究员，移动计算与健康医疗联合实验室主任，主要研究联邦学习与普适计算。",
        ai_relevance_score: 85,
        scholar: {
            source: "openalex",
            h_index: 48,
            citation_count: 9800,
            paper_count: 220,
            recent_papers: [
                { title: "FedHealth: A Federated Transfer Learning Framework for Wearable Healthcare", year: 2023, citations: 150, venue: "IEEE Intelligent Systems" },
                { title: "Federated Learning for Cross-Device Personalization", year: 2022, citations: 88, venue: "ACM Interactive Mobile Technologies" }
            ],
            interests: ["Federated Learning", "Ubiquitous Computing", "Human-Computer Interaction"]
        },
        social: [
            { platform: "wechat", title: "中科院计算所陈益强团队：面向健康的联邦学习技术", url: "https://mp.weixin.qq.com/s/demo5", description: "解读医疗场景下的隐私计算与模型训练。" }
        ]
    },
    {
        id: "ucas_ia_001",
        name: "张兆翔",
        name_en: "Zhaoxiang Zhang",
        university: "中国科学院大学",
        department: "自动化研究所",
        title: "研究员",
        research_areas: ["计算机视觉", "类脑智能", "模式识别"],
        email: "zhaoxiang.zhang@ia.ac.cn",
        homepage_url: "http://people.ucas.edu.cn/~zhaoxiangzhang",
        profile_url: "http://www.ia.cas.cn/rcdw/yjry_zghjgc/201407/t20140702_4147514.html",
        bio: "中科院自动化所研究员，主要关注深度学习、类脑智能及智能视觉监控。",
        ai_relevance_score: 92,
        scholar: {
            source: "openalex",
            h_index: 55,
            citation_count: 14000,
            paper_count: 240,
            recent_papers: [
                { title: "Brain-inspired Deep Neural Networks", year: 2024, citations: 65, venue: "Neural Networks" },
                { title: "Revisiting Self-supervised Learning for Visual Tasks", year: 2023, citations: 110, venue: "ICCV" }
            ],
            interests: ["Computer Vision", "Brain-Inspired Computing", "Pattern Recognition"]
        },
        social: [
            { platform: "wechat", title: "中科院自动化所张兆翔：走向生物启发的通用智能", url: "https://mp.weixin.qq.com/s/demo6", description: "结合脑科学研究类脑神经网络的探索。" }
        ]
    },
    {
        id: "bupt_ai_001",
        name: "张闯",
        name_en: "Chuang Zhang",
        university: "北京邮电大学",
        department: "人工智能学院",
        title: "教授",
        research_areas: ["模式识别", "深度学习", "智能信息处理"],
        email: "zcheng@bupt.edu.cn",
        homepage_url: "https://teacher.bupt.edu.cn/zhangchuang/zh_CN/index.htm",
        profile_url: "https://ai.bupt.edu.cn/info/1023/1183.htm",
        bio: "北京邮电大学人工智能学院教授，副院长，主要从事模式识别、图像处理及神经网络算法研究。",
        ai_relevance_score: 82,
        scholar: {
            source: "openalex",
            h_index: 32,
            citation_count: 3800,
            paper_count: 110,
            recent_papers: [
                { title: "Graph Neural Networks for Image Pattern Classification", year: 2023, citations: 45, venue: "IEEE TIP" },
                { title: "Unsupervised Domain Adaptation for Multi-spectral Classification", year: 2022, citations: 32, venue: "Pattern Recognition" }
            ],
            interests: ["Pattern Recognition", "Deep Learning", "Information Processing"]
        },
        social: [
            { platform: "wechat", title: "北邮人工智能学院张闯教授：多模态智能信息处理进展", url: "https://mp.weixin.qq.com/s/demo7", description: "从基础分类算法走向多模态分析。" }
        ]
    },
    {
        id: "bupt_cs_001",
        name: "马华东",
        name_en: "Huadong Ma",
        university: "北京邮电大学",
        department: "计算机学院",
        title: "教授",
        research_areas: ["物联网", "多媒体传感器网络", "计算机视觉"],
        email: "mhd@bupt.edu.cn",
        homepage_url: "https://teacher.bupt.edu.cn/mahuadong/zh_CN/index.htm",
        profile_url: "https://scs.bupt.edu.cn/info/1021/1188.htm",
        bio: "北京邮电大学计算机学院教授，国家级人才，主要研究多媒体计算与物联网技术。",
        ai_relevance_score: 84,
        scholar: {
            source: "openalex",
            h_index: 46,
            citation_count: 8500,
            paper_count: 190,
            recent_papers: [
                { title: "Visual IoT: Architecture, Computing and Challenges", year: 2023, citations: 55, venue: "IEEE Internet of Things Journal" },
                { title: "Spatiotemporal Video Analysis for Crowd Flow Estimation", year: 2022, citations: 42, venue: "ACM MM" }
            ],
            interests: ["Internet of Things", "Multimedia Sensor Networks", "Computer Vision"]
        },
        social: [
            { platform: "wechat", title: "北邮马华东教授：多媒体网络空间与智慧城市前沿", url: "https://mp.weixin.qq.com/s/demo8", description: "大范围多传感器网络的数据分析与计算框架。" }
        ]
    }
];

// Document Ready
document.addEventListener("DOMContentLoaded", () => {
    initApp();
});

// Initialize Application
async function initApp() {
    // Try fetching real data from data/professors.json
    try {
        console.log("Fetching real professor profiles...");
        const response = await fetch("../data/professors.json");
        if (response.ok) {
            professors = await response.json();
            console.log(`Loaded ${professors.length} real professor profiles.`);
        } else {
            console.warn("professors.json fetch failed, using built-in demo data.");
            professors = DEMO_DATA;
        }
    } catch (e) {
        console.warn("Could not load data/professors.json, falling back to demo data.", e);
        professors = DEMO_DATA;
    }

    // Safeguard empty data
    if (!professors || professors.length === 0) {
        professors = DEMO_DATA;
    }

    filteredProfessors = [...professors];
    
    // Bind event listeners
    bindEvents();
    
    // Perform initial render
    updateStats();
    applyFiltersAndSort();
}

// Bind Page Events
function bindEvents() {
    // Search input
    document.getElementById("search-input").addEventListener("input", (e) => {
        currentFilters.search = e.target.value.trim().toLowerCase();
        applyFiltersAndSort();
    });

    // University chip filter
    bindChipGroup("filter-university", (val) => {
        currentFilters.university = val;
        applyFiltersAndSort();
    });

    // Relevance chip filter
    bindChipGroup("filter-relevance", (val) => {
        currentFilters.relevance = val;
        applyFiltersAndSort();
    });

    // View toggles
    document.getElementById("view-grid").addEventListener("click", () => toggleView("grid"));
    document.getElementById("view-table").addEventListener("click", () => toggleView("table"));

    // Sort select
    document.getElementById("sort-select").addEventListener("change", (e) => {
        currentSort = e.target.value;
        applyFiltersAndSort();
    });

    // Close detail panel
    document.getElementById("btn-close-panel").addEventListener("click", closeDetailPanel);

    // Export button
    document.getElementById("btn-export-all").addEventListener("click", exportCurrentDataToCSV);
}

// Helper to bind chip selection
function bindChipGroup(groupId, callback) {
    const container = document.getElementById(groupId);
    container.addEventListener("click", (e) => {
        const chip = e.target.closest(".chip");
        if (!chip) return;
        
        container.querySelectorAll(".chip").forEach(c => c.classList.remove("active"));
        chip.classList.add("active");
        
        callback(chip.dataset.value);
    });
}

// View switcher
function toggleView(view) {
    currentView = view;
    document.getElementById("view-grid").classList.toggle("active", view === "grid");
    document.getElementById("view-table").classList.toggle("active", view === "table");
    
    document.getElementById("professors-grid").classList.toggle("hidden", view !== "grid");
    document.getElementById("professors-table-container").classList.toggle("hidden", view !== "table");
    
    renderResults();
}

// Update Summary Stats Header
function updateStats() {
    const total = professors.length;
    const hIndexes = professors.map(p => p.scholar?.h_index || 0).filter(h => h > 0);
    const avgH = hIndexes.length > 0 ? (hIndexes.reduce((a, b) => a + b, 0) / hIndexes.length).toFixed(1) : "N/A";
    const highRel = professors.filter(p => p.ai_relevance_score > 75).length;

    document.getElementById("stat-total-professors").textContent = total;
    document.getElementById("stat-avg-hindex").textContent = avgH;
    document.getElementById("stat-high-relevance").textContent = highRel;
}

// Filter and Sort Pipeline
function applyFiltersAndSort() {
    filteredProfessors = professors.filter(prof => {
        // 1. Search Query Match
        const nameMatch = prof.name.toLowerCase().includes(currentFilters.search) || 
                          (prof.name_en && prof.name_en.toLowerCase().includes(currentFilters.search));
        const deptMatch = prof.department.toLowerCase().includes(currentFilters.search);
        const areaMatch = prof.research_areas.some(a => a.toLowerCase().includes(currentFilters.search));
        
        let paperMatch = false;
        if (prof.scholar && prof.scholar.recent_papers) {
            paperMatch = prof.scholar.recent_papers.some(p => p.title.toLowerCase().includes(currentFilters.search));
        }

        const matchSearch = nameMatch || deptMatch || areaMatch || paperMatch;

        // 2. University Match
        const matchUni = currentFilters.university === "all" || prof.university === currentFilters.university;

        // 3. Relevance Match
        let matchRel = true;
        if (currentFilters.relevance === "high") {
            matchRel = prof.ai_relevance_score >= 75;
        } else if (currentFilters.relevance === "med") {
            matchRel = prof.ai_relevance_score >= 40 && prof.ai_relevance_score < 75;
        } else if (currentFilters.relevance === "low") {
            matchRel = prof.ai_relevance_score < 40;
        }

        return matchSearch && matchUni && matchRel;
    });

    // Sort
    filteredProfessors.sort((a, b) => {
        if (currentSort === "relevance_desc") {
            return b.ai_relevance_score - a.ai_relevance_score;
        } else if (currentSort === "hindex_desc") {
            return (b.scholar?.h_index || 0) - (a.scholar?.h_index || 0);
        } else if (currentSort === "citations_desc") {
            return (b.scholar?.citation_count || 0) - (a.scholar?.citation_count || 0);
        } else if (currentSort === "name_asc") {
            return a.name.localeCompare(b.name, "zh");
        }
        return 0;
    });

    renderResults();
}

// Render Results Grid/Table
function renderResults() {
    const gridContainer = document.getElementById("professors-grid");
    const tableBody = document.getElementById("professors-table-body");
    
    gridContainer.innerHTML = "";
    tableBody.innerHTML = "";

    if (filteredProfessors.length === 0) {
        const noDataHTML = `<div class="no-results card-glass" style="grid-column: 1/-1; text-align: center; color: var(--text-muted); padding: 40px;">
            <i class="fa-solid fa-folder-open" style="font-size: 40px; margin-bottom: 12px; display: block;"></i>
            没有找到符合条件的导师
        </div>`;
        gridContainer.innerHTML = noDataHTML;
        tableBody.innerHTML = `<tr><td colspan="8" style="text-align: center; color: var(--text-muted);">没有找到符合条件的导师</td></tr>`;
        return;
    }

    filteredProfessors.forEach(prof => {
        // Get relevance class
        let relevanceClass = "relevance-low";
        if (prof.ai_relevance_score >= 75) relevanceClass = "relevance-high";
        else if (prof.ai_relevance_score >= 40) relevanceClass = "relevance-med";

        // Get university class
        let uniClass = "uni-tsinghua";
        if (prof.university === "北京大学") uniClass = "uni-pku";
        else if (prof.university === "中国科学院大学") uniClass = "uni-ucas";
        else if (prof.university === "北京邮电大学") uniClass = "uni-bupt";

        // Render Grid Card
        const card = document.createElement("div");
        card.className = "professor-card";
        card.innerHTML = `
            <div class="card-top">
                <div class="card-name-section">
                    <h2>${prof.name}</h2>
                    <span class="title-tag">${prof.title || '导师'}</span>
                </div>
                <span class="badge badge-relevance ${relevanceClass}">AI 相关度 ${prof.ai_relevance_score}</span>
            </div>
            <div class="card-dept">
                <span class="uni-tag ${uniClass}">${prof.university}</span>
                <span style="margin-left: 8px;">${prof.department}</span>
            </div>
            <div class="card-tags">
                ${prof.research_areas.slice(0, 3).map(a => `<span class="card-tag">${a}</span>`).join('')}
            </div>
            <div class="card-stats">
                <div class="card-stat-item">
                    <span class="card-stat-label">h-index</span>
                    <span class="card-stat-val">${prof.scholar?.h_index || '-'}</span>
                </div>
                <div class="card-stat-item">
                    <span class="card-stat-label">总引用</span>
                    <span class="card-stat-val">${prof.scholar?.citation_count || '-'}</span>
                </div>
            </div>
        `;
        card.addEventListener("click", () => openDetailPanel(prof));
        gridContainer.appendChild(card);

        // Render Table Row
        const row = document.createElement("tr");
        row.innerHTML = `
            <td class="table-name">${prof.name}</td>
            <td><span class="uni-tag ${uniClass}">${prof.university}</span> <span style="font-size: 13px; color: var(--text-secondary); margin-left: 6px;">${prof.department}</span></td>
            <td>${prof.title || '-'}</td>
            <td><span class="badge badge-relevance ${relevanceClass}">${prof.ai_relevance_score}</span></td>
            <td class="table-hindex">${prof.scholar?.h_index || '-'}</td>
            <td class="table-hindex">${prof.scholar?.citation_count || '-'}</td>
            <td><div class="card-tags">${prof.research_areas.slice(0, 2).map(a => `<span class="card-tag">${a}</span>`).join('')}</div></td>
            <td><button class="btn-detail">详情</button></td>
        `;
        row.querySelector(".btn-detail").addEventListener("click", (e) => {
            e.stopPropagation();
            openDetailPanel(prof);
        });
        row.addEventListener("click", () => openDetailPanel(prof));
        tableBody.appendChild(row);
    });
}

// Slide-in Detail Panel
function openDetailPanel(prof) {
    const panel = document.getElementById("detail-panel");
    const body = document.getElementById("detail-panel-body");

    let uniClass = "uni-tsinghua";
    if (prof.university === "北京大学") uniClass = "uni-pku";
    else if (prof.university === "中国科学院大学") uniClass = "uni-ucas";
    else if (prof.university === "北京邮电大学") uniClass = "uni-bupt";

    let relevanceClass = "relevance-low";
    if (prof.ai_relevance_score >= 75) relevanceClass = "relevance-high";
    else if (prof.ai_relevance_score >= 40) relevanceClass = "relevance-med";

    // Social Media Items HTML
    let socialHTML = "";
    if (prof.social && prof.social.length > 0) {
        socialHTML = prof.social.map(s => {
            const isWechat = s.platform === "wechat";
            const iconClass = isWechat ? "fa-brands fa-weixin icon-wechat" : "fa-brands fa-bilibili icon-bilibili";
            return `
                <a href="${s.url}" target="_blank" class="social-item-link">
                    <i class="${iconClass}"></i>
                    <div>
                        <div style="font-weight: 500;">${s.title}</div>
                        ${s.description ? `<div style="font-size: 11px; color: var(--text-muted); margin-top: 2px;">${s.description}</div>` : ''}
                    </div>
                </a>
            `;
        }).join('');
    } else {
        socialHTML = `<div style="color: var(--text-muted); font-size: 13px;">暂未采集到社交媒体与招生信息</div>`;
    }

    // Recent Papers HTML
    let papersHTML = "";
    if (prof.scholar && prof.scholar.recent_papers && prof.scholar.recent_papers.length > 0) {
        papersHTML = prof.scholar.recent_papers.map(p => `
            <div class="paper-item">
                <div class="paper-title">${p.title}</div>
                <div class="paper-meta">
                    <span>${p.venue || '未知会议/期刊'}</span>
                    <span>${p.year}年 • ${p.citations}引用</span>
                </div>
            </div>
        `).join('');
    } else {
        papersHTML = `<div style="color: var(--text-muted); font-size: 13px;">暂无学术论文数据</div>`;
    }

    body.innerHTML = `
        <div class="detail-intro-section">
            <div class="detail-name-row">
                <div>
                    <h2>${prof.name}</h2>
                    ${prof.name_en ? `<div class="detail-sub">${prof.name_en}</div>` : ''}
                </div>
                <span class="badge badge-relevance ${relevanceClass}">AI相关度 ${prof.ai_relevance_score}</span>
            </div>
            
            <div class="detail-sub">
                <span class="uni-tag ${uniClass}">${prof.university}</span>
                <span style="margin-left: 8px;">${prof.department} • ${prof.title || '导师'}</span>
            </div>

            <div class="detail-contact-list">
                ${prof.email ? `
                <div class="contact-item">
                    <i class="fa-solid fa-envelope" style="color: var(--accent-blue)"></i>
                    <span>${prof.email}</span>
                </div>` : ''}
                ${prof.phone ? `
                <div class="contact-item">
                    <i class="fa-solid fa-phone" style="color: var(--accent-blue)"></i>
                    <span>${prof.phone}</span>
                </div>` : ''}
                ${prof.homepage_url ? `
                <div class="contact-item">
                    <i class="fa-solid fa-globe" style="color: var(--accent-cyan)"></i>
                    <a href="${prof.homepage_url}" target="_blank">个人/实验室主页</a>
                </div>` : ''}
                ${prof.profile_url ? `
                <div class="contact-item">
                    <i class="fa-solid fa-building" style="color: var(--accent-purple)"></i>
                    <a href="${prof.profile_url}" target="_blank">院校官网师资页</a>
                </div>` : ''}
                ${prof.scholar?.scholar_url ? `
                <div class="contact-item">
                    <i class="fa-solid fa-graduation-cap" style="color: var(--accent-green)"></i>
                    <a href="${prof.scholar.scholar_url}" target="_blank">学术画像 (Scholar Profile)</a>
                </div>` : ''}
            </div>
        </div>

        ${prof.bio ? `
        <div>
            <div class="panel-section-title">个人简介</div>
            <div style="font-size: 13px; color: var(--text-secondary); line-height: 1.6; background: rgba(255,255,255,0.02); padding: 12px; border-radius: 8px; border: 1px solid var(--border-color)">
                ${prof.bio}
            </div>
        </div>` : ''}

        <div>
            <div class="panel-section-title">研究方向</div>
            <div class="card-tags">
                ${prof.research_areas.map(a => `<span class="card-tag" style="font-size: 12px; padding: 4px 10px;">${a}</span>`).join('')}
            </div>
        </div>

        <div>
            <div class="panel-section-title">学术指标 (h-index: ${prof.scholar?.h_index || '-'})</div>
            <div style="display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 12px; text-align: center;">
                <div style="background: rgba(255,255,255,0.02); border: 1px solid var(--border-color); padding: 10px; border-radius: 8px;">
                    <div style="font-size: 11px; color: var(--text-muted)">h-index</div>
                    <div style="font-size: 18px; font-weight: 700; font-family: 'JetBrains Mono', monospace; color: var(--accent-purple)">${prof.scholar?.h_index || '-'}</div>
                </div>
                <div style="background: rgba(255,255,255,0.02); border: 1px solid var(--border-color); padding: 10px; border-radius: 8px;">
                    <div style="font-size: 11px; color: var(--text-muted)">总引用数</div>
                    <div style="font-size: 18px; font-weight: 700; font-family: 'JetBrains Mono', monospace; color: var(--accent-cyan)">${prof.scholar?.citation_count || '-'}</div>
                </div>
                <div style="background: rgba(255,255,255,0.02); border: 1px solid var(--border-color); padding: 10px; border-radius: 8px;">
                    <div style="font-size: 11px; color: var(--text-muted)">论文数</div>
                    <div style="font-size: 18px; font-weight: 700; font-family: 'JetBrains Mono', monospace; color: var(--accent-green)">${prof.scholar?.paper_count || '-'}</div>
                </div>
            </div>
        </div>

        <div>
            <div class="panel-section-title">代表论文</div>
            <div class="detail-papers-list">
                ${papersHTML}
            </div>
        </div>

        <div>
            <div class="panel-section-title">网络舆情与招生信息</div>
            <div class="detail-social-list">
                ${socialHTML}
            </div>
        </div>
    `;

    panel.classList.add("open");
}

// Close detail panel
function closeDetailPanel() {
    document.getElementById("detail-panel").classList.remove("open");
}

// Export currently filtered professors to CSV in browser
function exportCurrentDataToCSV() {
    if (filteredProfessors.length === 0) return;
    
    // Header columns
    const headers = ["姓名", "学校", "院系", "职称", "AI相关度评分", "h-index", "总引用数", "论文数", "邮箱", "官网链接", "研究方向"];
    
    const rows = filteredProfessors.map(p => [
        p.name,
        p.university,
        p.department,
        p.title,
        p.ai_relevance_score,
        p.scholar?.h_index || 0,
        p.scholar?.citation_count || 0,
        p.scholar?.paper_count || 0,
        p.email || "",
        p.profile_url || "",
        p.research_areas.join(" | ")
    ]);

    // Build CSV content
    let csvContent = "\ufeff"; // BOM for Chinese Excel rendering
    csvContent += headers.map(h => `"${h.replace(/"/g, '""')}"`).join(",") + "\n";
    
    rows.forEach(r => {
        csvContent += r.map(val => {
            const strVal = String(val);
            return `"${strVal.replace(/"/g, '""')}"`;
        }).join(",") + "\n";
    });

    // Download trigger
    const blob = new Blob([csvContent], { type: "text/csv;charset=utf-8;" });
    const link = document.createElement("a");
    const url = URL.createObjectURL(blob);
    link.setAttribute("href", url);
    link.setAttribute("download", `gleanix_ai_mentors_${new Date().toISOString().slice(0,10)}.csv`);
    link.style.visibility = 'hidden';
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
}
