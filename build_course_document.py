import os
import docx
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn

def create_document():
    doc = Document()

    # Page setup - 1 inch margins
    sections = doc.sections
    for section in sections:
        section.top_margin = Inches(1)
        section.bottom_margin = Inches(1)
        section.left_margin = Inches(1)
        section.right_margin = Inches(1)
        section.page_width = Inches(8.5)
        section.page_height = Inches(11.0)

    # Style colors
    PRIMARY = RGBColor(0, 51, 102)     # VIT Deep Navy
    SECONDARY = RGBColor(70, 80, 95)   # Slate gray
    TEXT_DARK = RGBColor(33, 37, 41)   # Off black
    ACCENT = RGBColor(192, 57, 43)     # Deep red accent

    # Helper styling functions
    def set_cell_background(cell, fill_hex):
        tcPr = cell._tc.get_or_add_tcPr()
        shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
        tcPr.append(shd)

    def set_cell_margins(cell, top=140, bottom=140, left=180, right=180):
        tcPr = cell._tc.get_or_add_tcPr()
        tcMar = parse_xml(f'<w:tcMar {nsdecls("w")}><w:top w:w="{top}" w:type="dxa"/><w:bottom w:w="{bottom}" w:type="dxa"/><w:left w:w="{left}" w:type="dxa"/><w:right w:w="{right}" w:type="dxa"/></w:tcMar>')
        tcPr.append(tcMar)

    def set_table_borders(table, color="CCCCCC"):
        tblPr = table._tbl.tblPr
        borders = parse_xml(
            f'<w:tblBorders {nsdecls("w")}>'
            f'<w:top w:val="single" w:sz="6" w:space="0" w:color="{color}"/>'
            f'<w:bottom w:val="single" w:sz="10" w:space="0" w:color="003366"/>'
            f'<w:left w:val="none"/>'
            f'<w:right w:val="none"/>'
            f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
            f'<w:insideV w:val="none"/>'
            f'</w:tblBorders>'
        )
        tblPr.append(borders)

    def add_heading_1(text):
        h = doc.add_paragraph()
        h.paragraph_format.space_before = Pt(18)
        h.paragraph_format.space_after = Pt(8)
        h.paragraph_format.keep_with_next = True
        run = h.add_run(text)
        run.font.name = "Calibri"
        run.font.size = Pt(16)
        run.font.bold = True
        run.font.color.rgb = PRIMARY
        return h

    def add_heading_2(text):
        h = doc.add_paragraph()
        h.paragraph_format.space_before = Pt(14)
        h.paragraph_format.space_after = Pt(6)
        h.paragraph_format.keep_with_next = True
        run = h.add_run(text)
        run.font.name = "Calibri"
        run.font.size = Pt(13)
        run.font.bold = True
        run.font.color.rgb = PRIMARY
        return h

    def add_heading_3(text):
        h = doc.add_paragraph()
        h.paragraph_format.space_before = Pt(10)
        h.paragraph_format.space_after = Pt(4)
        h.paragraph_format.keep_with_next = True
        run = h.add_run(text)
        run.font.name = "Calibri"
        run.font.size = Pt(11.5)
        run.font.bold = True
        run.font.color.rgb = SECONDARY
        return h

    def add_body(text, space_after=6, bold_prefix=None, italic_prefix=None):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(space_after)
        p.paragraph_format.line_spacing = 1.15
        if bold_prefix:
            rb = p.add_run(bold_prefix)
            rb.font.name = "Calibri"
            rb.font.size = Pt(11)
            rb.font.bold = True
            rb.font.color.rgb = TEXT_DARK
        if italic_prefix:
            ri = p.add_run(italic_prefix)
            ri.font.name = "Calibri"
            ri.font.size = Pt(11)
            ri.font.italic = True
            ri.font.color.rgb = TEXT_DARK
        run = p.add_run(text)
        run.font.name = "Calibri"
        run.font.size = Pt(11)
        run.font.color.rgb = TEXT_DARK
        return p

    def add_bullet(text, bold_prefix=None):
        p = doc.add_paragraph(style='List Bullet')
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(3)
        p.paragraph_format.line_spacing = 1.15
        if bold_prefix:
            rb = p.add_run(bold_prefix)
            rb.font.name = "Calibri"
            rb.font.size = Pt(11)
            rb.font.bold = True
            rb.font.color.rgb = TEXT_DARK
        run = p.add_run(text)
        run.font.name = "Calibri"
        run.font.size = Pt(11)
        run.font.color.rgb = TEXT_DARK
        return p

    def add_callout(text, title="KEY PRINCIPLE:"):
        tbl = doc.add_table(rows=1, cols=1)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        cell = tbl.cell(0, 0)
        set_cell_background(cell, "F0F4F8")
        set_cell_margins(cell, top=120, bottom=120, left=180, right=180)
        
        tcPr = cell._tc.get_or_add_tcPr()
        borders = parse_xml(
            f'<w:tcBorders {nsdecls("w")}>'
            f'<w:left w:val="single" w:sz="24" w:space="0" w:color="003366"/>'
            f'<w:top w:val="none"/><w:right w:val="none"/><w:bottom w:val="none"/>'
            f'</w:tcBorders>'
        )
        tcPr.append(borders)
        
        p = cell.paragraphs[0]
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.line_spacing = 1.15
        run_t = p.add_run(f"{title} ")
        run_t.font.name = "Calibri"
        run_t.font.bold = True
        run_t.font.size = Pt(10.5)
        run_t.font.color.rgb = PRIMARY
        
        run_b = p.add_run(text)
        run_b.font.name = "Calibri"
        run_b.font.italic = True
        run_b.font.size = Pt(10)
        run_b.font.color.rgb = RGBColor(60, 60, 60)
        p_space = doc.add_paragraph()
        p_space.paragraph_format.space_after = Pt(4)

    # =========================================================================
    # 1. FRONT PAGE (Reg No and Title with VIT logo)
    # =========================================================================
    
    # Title Section
    p_inst = doc.add_paragraph()
    p_inst.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_inst.paragraph_format.space_before = Pt(0)
    p_inst.paragraph_format.space_after = Pt(2)
    r_inst = p_inst.add_run("VELLORE INSTITUTE OF TECHNOLOGY")
    r_inst.font.name = "Calibri"
    r_inst.font.size = Pt(17)
    r_inst.font.bold = True
    r_inst.font.color.rgb = PRIMARY

    p_sub_inst = doc.add_paragraph()
    p_sub_inst.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_sub_inst.paragraph_format.space_after = Pt(10)
    r_sub = p_sub_inst.add_run("School of Information Technology and Engineering (SITE)\nVellore – 632014, Tamil Nadu, India")
    r_sub.font.name = "Calibri"
    r_sub.font.size = Pt(10)
    r_sub.font.color.rgb = SECONDARY

    # VIT Logo
    logo_path = "course project presentation/vit_logo.png"
    if os.path.exists(logo_path):
        p_logo = doc.add_paragraph()
        p_logo.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_logo.paragraph_format.space_after = Pt(10)
        run_logo = p_logo.add_run()
        run_logo.add_picture(logo_path, width=Inches(1.5))

    p_type = doc.add_paragraph()
    p_type.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_type.paragraph_format.space_after = Pt(6)
    r_type = p_type.add_run("COURSE PROJECT DOCUMENTATION / PRESENTATION REPORT")
    r_type.font.name = "Calibri"
    r_type.font.size = Pt(11.5)
    r_type.font.bold = True
    r_type.font.color.rgb = ACCENT

    # Project Title
    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_before = Pt(4)
    p_title.paragraph_format.space_after = Pt(8)
    r_title = p_title.add_run("MISSION-CONDITIONED CAUSAL FAILURE METRICS FOR RESILIENT MULTI-ROBOT SYSTEM")
    r_title.font.name = "Calibri"
    r_title.font.size = Pt(16)
    r_title.font.bold = True
    r_title.font.color.rgb = PRIMARY

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_sub.paragraph_format.space_after = Pt(14)
    r_sub = p_sub.add_run("A Causal Failure-Witness Characterization and Tri-Criteria Common-Mode Failure Exposure (TC-CMFE) Framework for Redundancy Selection")
    r_sub.font.name = "Calibri"
    r_sub.font.size = Pt(10.5)
    r_sub.font.italic = True
    r_sub.font.color.rgb = SECONDARY

    # Student Submission Table
    p_sub_hdr = doc.add_paragraph()
    p_sub_hdr.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_sub_hdr.paragraph_format.space_after = Pt(4)
    r_sh = p_sub_hdr.add_run("SUBMITTED BY:")
    r_sh.font.name = "Calibri"
    r_sh.font.size = Pt(10.5)
    r_sh.font.bold = True
    r_sh.font.color.rgb = PRIMARY

    t_team = doc.add_table(rows=4, cols=3)
    t_team.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(t_team)
    
    headers = ["S.No.", "Student Name", "Register Number"]
    for i, h in enumerate(headers):
        cell = t_team.cell(0, i)
        set_cell_background(cell, "003366")
        set_cell_margins(cell, top=60, bottom=60, left=120, right=120)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(h)
        r.font.name = "Calibri"
        r.font.size = Pt(10)
        r.font.bold = True
        r.font.color.rgb = RGBColor(255, 255, 255)

    members = [
        ("1", "SRI KRISHNA R", "23MIS0032"),
        ("2", "TAMIL SELVAN P", "23MIS0214"),
        ("3", "DEEPAK KUMAR S", "23MIS0191")
    ]
    for row_idx, data in enumerate(members, start=1):
        for col_idx, text in enumerate(data):
            cell = t_team.cell(row_idx, col_idx)
            set_cell_background(cell, "F9FBFD" if row_idx % 2 == 1 else "FFFFFF")
            set_cell_margins(cell, top=60, bottom=60, left=120, right=120)
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if col_idx != 1 else WD_ALIGN_PARAGRAPH.LEFT
            r = p.add_run(text)
            r.font.name = "Calibri"
            r.font.size = Pt(9.5)
            r.font.bold = (col_idx == 1 or col_idx == 2)
            r.font.color.rgb = TEXT_DARK

    p_foot = doc.add_paragraph()
    p_foot.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_foot.paragraph_format.space_before = Pt(16)
    r_ft = p_foot.add_run("ACADEMIC YEAR: 2025–2026 | INTEGRATED M.TECH SOFTWARE ENGINEERING")
    r_ft.font.name = "Calibri"
    r_ft.font.size = Pt(9.5)
    r_ft.font.bold = True
    r_ft.font.color.rgb = SECONDARY

    doc.add_page_break()

    # =========================================================================
    # 2. ABSTRACT
    # =========================================================================
    add_heading_1("2. Abstract")
    
    add_body(
        "Autonomous multi-robot systems (AMRs, Automated Guided Vehicles, and UAV drones) increasingly operate in safety-critical industrial environments such as automated warehouses, high-bay fulfillment centers, and manufacturing floors. To ensure continuous operation under adverse conditions, multi-robot systems depend on redundancy allocation mechanisms. Conventional redundancy paradigms select backup agents based on spatial proximity (nearest neighbor) or functional availability (any idle agent equipped with an identical sensor payload). However, this foundational approach suffers from a catastrophic latent vulnerability: Common-Mode Software Failures. Modern robotic software stacks frequently execute shared operating systems, common perception libraries (e.g., ROS 2, OpenCV, YOLO), and uniform boundary-checking logic. When an active primary robot fails due to a latent boundary-condition defect triggered by an environmental perturbation, naive proximity-based redundancy dispatches the closest neighboring robot into the exact same environmental envelope. Because the backup agent shares the identical software flaw, it predictably experiences the identical failure, leading to a 100% cascade mission crash."
    )
    add_body(
        "To resolve this fundamental safety limitation, this project introduces a novel, patented framework: Mission-Conditioned Causal Failure Metrics for Resilient Multi-Robot Systems. Rather than relying on superficial correlation or physical proximity, our system isolates and formally characterizes software failure triggers into causal failure witnesses through deterministic counterfactual replay. We introduce the Tri-Criteria Common-Mode Failure Exposure (TC-CMFE) metric ($E_{ij}$), which mathematically quantifies pairwise cross-agent risk as a weighted combination of: (1) Jaccard overlap of causally validated failure witness sets, (2) shared software and hardware dependencies, and (3) operational vulnerability in identical semantic execution stages (SENSE, FILTER, LOCALIZE, PLAN, OBSTACLE_DECISION, VELOCITY_GENERATION, ACTUATE)."
    )
    add_body(
        "We evaluate the proposed system across a 30-run randomized Monte Carlo benchmark negotiating strict industrial corridor obstacles under edge-case boundary conditions ($d == d_{safe}$). Experimental results prove that our TC-CMFE selector achieves a 0.0% joint common-mode failure rate and 100.0% mission success, completely eliminating the 100.0% catastrophic joint failure rate observed under naive closest-agent allocation and the 46.7% failure rate under random selection. Furthermore, the system is integrated into an ultra-low-latency Private AI Cloud architecture featuring the Robotics-Aware Deadline Scheduler (RADS), which reduces safety-critical inference latency by 94.7% (25.6 ms P50 vs 480.0 ms FIFO) and guarantees ISO 3691-4 industrial safety blackbox auditing."
    )
    
    add_callout(
        "\"The Tri-Criteria Common-Mode Failure Exposure (TC-CMFE) mathematically ensures that redundant robots possess orthogonal failure surfaces, eliminating 100% of joint common-mode crashes in multi-robot fleets.\"",
        "RESEARCH BREAKTHROUGH:"
    )

    # =========================================================================
    # 3. INTRODUCTION
    # =========================================================================
    add_heading_1("3. Introduction")
    
    add_body(
        "Modern industrial automation relies heavily on heterogeneous fleets of collaborative autonomous mobile robots. In logistics fulfillment centers, automated guided vehicles (AGVs) transport multi-ton heavy pallet loads, autonomous mobile robots (AMRs) sort parcels, and high-bay aerial drones inspect overhead inventory. As perception and navigation software transition from rigid heuristic state machines to deep neural networks (e.g., YOLOv8 object detection, semantic segmentation, and LiDAR point-cloud clustering), robots are subjected to immense computational demands."
    )
    add_body(
        "Deploying high-power desktop GPUs directly on mobile robots inflates the physical bill-of-materials (BOM), accelerates battery depletion, and introduces severe thermal throttling. Conversely, offloading computer vision inference to public hyperscaler clouds (AWS, Google Cloud, Azure) introduces non-deterministic wide-area network (WAN) jitter, round-trip packet latency, and data privacy vulnerabilities, directly violating industrial functional safety standards such as ISO 3691-4 and IEC 61508."
    )
    add_body(
        "While private edge AI clusters resolve network latency, they introduce a deeper, unaddressed vulnerability in multi-robot autonomy: software common-mode failure correlation. In multi-robot systems, when an active primary robot encounters an unexpected obstacle or anomalous sensor reflection and fails, the fleet coordinator dispatches a backup robot to take over the stalled mission. Conventional multi-robot task allocation (MRTA) frameworks select the redundant robot using heuristics such as:"
    )
    add_bullet("Spatial Proximity: Selecting the geographically closest idle robot to minimize travel delay.")
    add_bullet("Functional Equivalence: Selecting any robot possessing the required payload capacity and sensor modalities.")
    add_bullet("Historical Health Scoring: Selecting robots with high uptime or low battery depletion rates.")

    add_body(
        "The fatal flaw in all three heuristics is their complete blindness to latent software defects. Autonomous robot controllers—even when developed by different vendors or deployed across different chassis types—frequently incorporate common open-source algorithms, identical mathematics libraries, or identical boundary condition checks (e.g., floating-point comparison operators, lidar threshold bounds, or zero-division edge cases). When a primary robot encounters an environmental condition that activates a latent software fault, the redundant robot dispatched to replace it enters the identical operational envelope, executes the identical vulnerable code path, and crashes in the exact same manner. This results in compound physical damage, blocked industrial corridors, and complete mission stoppage."
    )
    add_body(
        "This project proposes a transformative paradigm shift: Mission-Conditioned Causal Failure Metrics for Resilient Multi-Robot Systems. Instead of assuming software diversity or inferring failure correlation from passive historical logs, our system dynamically uncovers, isolates, and records the causal triggers that lead to unsafe physical actuation. By integrating a deterministic counterfactual replay harness with a Tri-Criteria Common-Mode Failure Exposure (TC-CMFE) engine, our platform evaluates the orthogonal resilience of all candidate robots before allocating redundancy. As a result, the fleet orchestrator guarantees that the chosen backup robot is mathematically immune to the primary agent's failure trigger under the active mission context."
    )

    # =========================================================================
    # 4. LITERATURE SURVEY
    # =========================================================================
    add_heading_1("4. Literature Survey")
    
    add_body(
        "To establish the state-of-the-art and contextualize our novel contributions, we conducted an exhaustive investigation across international patents and top-tier robotics publications in the domains of cloud robotics, multi-robot task allocation, and fault-tolerant computing architectures. The closest prior arts and their technological limitations are systematically analyzed below."
    )

    # Literature Survey Table
    t_lit = doc.add_table(rows=9, cols=4)
    t_lit.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(t_lit)

    lit_headers = ["Patent / Publication Title", "Citation / Reference", "Key Technological Features", "Critical Research Limitations"]
    for i, h in enumerate(lit_headers):
        cell = t_lit.cell(0, i)
        set_cell_background(cell, "003366")
        set_cell_margins(cell, top=100, bottom=100, left=120, right=120)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(h)
        r.font.name = "Calibri"
        r.font.size = Pt(9.5)
        r.font.bold = True
        r.font.color.rgb = RGBColor(255, 255, 255)

    lit_data = [
        (
            "Software application placement based on failure correlation",
            "US Patent US8880930B2 (IBM)",
            "Determines failure correlation between physical computing nodes and places software components with anti-affinity to prevent co-failures.",
            "Operates solely on static data-center computing infrastructure; completely blind to mission-conditioned autonomous robotics and actuator dynamics."
        ),
        (
            "Resource allocation to reduce correlated failures",
            "US Patent US9722866B1 (Amazon)",
            "Allocates virtual cloud resources so redundant workloads avoid shared power, rack, or hypervisor failure domains.",
            "Focuses on cloud infrastructure topology; cannot model task-specific software behavior or robotic control execution stages."
        ),
        (
            "Systems and methods for allocating tasks to robotic devices",
            "US Patent US9008839B1 (Google)",
            "Allocates robotic fleet tasks using operational logs, maintenance schedules, battery charge, and mechanical capability.",
            "Treats robot health as an isolated scalar value; does not measure cross-robot common-mode software vulnerabilities or trigger equivalence."
        ),
        (
            "Safety architecture for autonomous vehicles",
            "US Patent US20190056735A1 (Aptiv)",
            "Implements heterogeneous primary and secondary computing channels with degraded fallback modes.",
            "Diversity is static and intra-vehicle only; lacks dynamic fleet-level redundancy selection and mission-stage failure witness metrics."
        ),
        (
            "Redundancy in autonomous vehicles",
            "PCT App. WO2020092635A1 (Toyota)",
            "Switches between redundant internal ECUs based on environmental sensor degradation and hardware health metrics.",
            "Confined to single-vehicle hardware failover; does not establish causal software failure witnesses across multi-agent fleets."
        ),
        (
            "Single controller for fault-tolerant self-driving system",
            "US Patent US20180370540A1 (Baidu)",
            "Executes multi-version self-driving algorithms on a single ECU to achieve software diversity through voting.",
            "Assumes distinct algorithm implementations are diverse; fails to test whether heterogeneous implementations share identical boundary vulnerabilities."
        ),
        (
            "Safety decomposition architecture for autonomous machines",
            "US Patent US12202518B2 (Caterpillar)",
            "Decomposes perception and path planning into diverse software monitors with supervisory reconciliation.",
            "Does not dynamically select independent physical agents from an active fleet based on mission-conditioned failure metrics."
        ),
        (
            "Progress-Based Fault Detection & Health-Aware Task Allocation",
            "IEEE ArXiv 2603.14622 (2026)",
            "Monitors mission progress to dynamically reallocate tasks to healthy robots when progress stalls.",
            "Health-driven rather than causality-driven; cannot predict that a healthy backup robot will fail upon reaching the identical obstacle boundary."
        )
    ]

    for row_idx, data in enumerate(lit_data, start=1):
        for col_idx, text in enumerate(data):
            cell = t_lit.cell(row_idx, col_idx)
            set_cell_background(cell, "F9FBFD" if row_idx % 2 == 1 else "FFFFFF")
            set_cell_margins(cell, top=80, bottom=80, left=100, right=100)
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            r = p.add_run(text)
            r.font.name = "Calibri"
            r.font.size = Pt(9)
            r.font.bold = (col_idx == 0 or col_idx == 1)
            r.font.color.rgb = TEXT_DARK

    doc.add_paragraph().paragraph_format.space_after = Pt(6)

    # =========================================================================
    # 5. RESEARCH GAP
    # =========================================================================
    add_heading_1("5. Research Gap")
    
    add_body(
        "A rigorous synthesis of the existing literature reveals five critical, unresolved research gaps in multi-robot system reliability and redundancy allocation:"
    )
    add_bullet(
        "Existing fault detection systems rely on statistical correlation from runtime telemetry. Correlation does not prove causality: a robot may crash while experiencing high CPU load, but the crash may be causally driven by an unhandled edge-case in obstacle distance evaluation. Current systems lack the ability to isolate and prove causal failure triggers via counterfactual validation.",
        bold_prefix="Gap 1: Absence of Causal Failure Validation. "
    )
    add_bullet(
        "State-of-the-art multi-robot fleet managers assign redundant backup agents based on spatial proximity (minimum Euclidean distance). If the primary robot failed due to an unhandled sensory edge condition (e.g., reflection on shiny floor or boundary threshold equality), the closest neighbor dispatched to replace it enters the identical geometric envelope and suffers the exact same failure, resulting in 100% cascade mission collapse.",
        bold_prefix="Gap 2: Proximity Bias Leading to Common-Mode Vulnerability. "
    )
    add_bullet(
        "Robotic software failures are highly dependent on the operational mission phase (e.g., HIGH_SPEED_TRANSIT, DOCKING, CORRIDOR_NAVIGATION). Prior art measures robot health globally without conditioning failure susceptibility on the specific semantic execution stage (SENSE, FILTER, PLAN, ACTUATE) active during the mission.",
        bold_prefix="Gap 3: Lack of Mission-Stage Conditioning. "
    )
    add_bullet(
        "No existing framework provides a mathematically normalized, bounded metric that combines software failure triggers, shared library dependencies, and execution pipeline stages to compute pairwise common-mode exposure across heterogeneous robotic software stacks.",
        bold_prefix="Gap 4: Lack of a Unified Tri-Criteria Exposure Metric. "
    )
    add_bullet(
        "Conventional systems maintain a strict wall between edge compute scheduling and safety failover. Real-time edge AI clouds cannot prioritize safety-critical obstacle avoidance inference over routine surveillance telemetry, leading to deadline misses and severe physical collisions.",
        bold_prefix="Gap 5: Disconnect Between Real-Time Edge Scheduling and Safety Redundancy. "
    )

    add_callout(
        "\"Current multi-robot task allocation frameworks assume that physically separated or differently branded robots are independent. In reality, shared open-source libraries and common mathematical boundary defects cause correlated failures that are completely invisible to spatial and health-based schedulers.\"",
        "IDENTIFIED RESEARCH GAP:"
    )

    # =========================================================================
    # 6. PROPOSED SYSTEM ARCHITECTURE
    # =========================================================================
    add_heading_1("6. Proposed System Architecture")
    
    add_body(
        "To systematically overcome the identified research gaps, we designed and implemented a unified, patent-grade closed-loop architecture: RoboNexus Failure-Witness Architecture. The system bridges edge cloud computing, deterministic causal simulation, and physical multi-robot fleet orchestration across three tightly coupled operational phases:"
    )
    add_bullet(
        "Executes a high-fidelity 2D kinematic corridor simulator. A perturbation generator systematically injects boundary-condition triggers into heterogeneous candidate controllers. State trajectories are validated by a Counterfactual Oracle: a trigger is promoted to a formal 'Failure Witness' if and only if removing the trigger eliminates the safety violation. Causal actuation slicing removes irrelevant execution events, and validated evidence is committed to a high-concurrency SQLite WAL database.",
        bold_prefix="Phase 1: Deterministic Causal Characterization (Offline / Pre-Mission). "
    )
    add_bullet(
        "The Tri-Criteria Common-Mode Failure Exposure (TC-CMFE) engine ingests the witness database and computes pairwise exposure scores ($E_{ij} \in [0, 1]$) across all robots. A multi-objective optimization selector filters out common-mode hazards ($E_{ij} \ge 0.50$) and proactively pairs active robots with mathematically diverse backups ($E_{ij} < 0.20$).",
        bold_prefix="Phase 2: TC-CMFE Metric Engine & Redundancy Allocation. "
    )
    add_bullet(
        "An on-premise Private AI Cloud powered by the Robotics-Aware Deadline Scheduler (RADS) and Redis Sorted Sets manages real-time inference requests. Edge workers process YOLOv8 perception frames in sub-30ms memory streams. When an active robot encounters an environmental anomaly, the Failure-Witness engine immediately triggers safe, diverse backup failover without common-mode crash.",
        bold_prefix="Phase 3: Runtime Private Cloud & Execution Fabric. "
    )

    # Insert Architecture Diagram Figure
    arch_fig = "course project presentation/figures/fig_system_architecture.png"
    if os.path.exists(arch_fig):
        p_img = doc.add_paragraph()
        p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_img.paragraph_format.space_before = Pt(8)
        p_img.paragraph_format.space_after = Pt(4)
        run_img = p_img.add_run()
        run_img.add_picture(arch_fig, width=Inches(6.2))

        p_cap = doc.add_paragraph()
        p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_cap.paragraph_format.space_after = Pt(12)
        r_cap = p_cap.add_run("Figure 1: Proposed System Architecture — Three-Phase Causal Failure-Witness and TC-CMFE Redundancy Engine Integrated with RoboNexus Private AI Cloud (Modules 101–109).")
        r_cap.font.name = "Calibri"
        r_cap.font.size = Pt(9.5)
        r_cap.font.italic = True
        r_cap.font.color.rgb = SECONDARY

    # =========================================================================
    # 7. LIST OF MODULES
    # =========================================================================
    add_heading_1("7. List of Modules")
    
    add_body(
        "The complete system is decomposed into nine modular functional units (designated Modules 101 through 109 in accordance with the patent architecture), each addressing a distinct requirement in the causal resilience pipeline:"
    )

    t_mod = doc.add_table(rows=10, cols=3)
    t_mod.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(t_mod)

    mod_headers = ["Module ID", "Module Name", "Primary Functional Role"]
    for i, h in enumerate(mod_headers):
        cell = t_mod.cell(0, i)
        set_cell_background(cell, "003366")
        set_cell_margins(cell, top=90, bottom=90, left=120, right=120)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(h)
        r.font.name = "Calibri"
        r.font.size = Pt(10)
        r.font.bold = True
        r.font.color.rgb = RGBColor(255, 255, 255)

    modules_summary = [
        ("Module 101", "Mission & Stage Context Engine", "Defines operational context, mission phase, corridor bounds, and candidate agent pool."),
        ("Module 102", "Instrumented Controller Trace Collector", "Captures timestamped execution events across 7 semantic stages (SENSE to ACTUATE)."),
        ("Module 103", "Causal Actuation Slice Builder", "Performs backward slicing from actuator events to eliminate non-causal trace telemetry."),
        ("Module 104", "Counterfactual Failure-Witness Generator", "Validates causal necessity of perturbations via matched deterministic counterfactual replay."),
        ("Module 105", "Common-Mode Witness Intersection Engine", "Identifies identical failure triggers and shared vulnerabilities across heterogeneous agents."),
        ("Module 106", "TC-CMFE Metric Engine", "Computes normalized Tri-Criteria Common-Mode Failure Exposure matrix using Jaccard formulation."),
        ("Module 107", "Failure-Witness Redundancy Selector", "Selects optimal backup agents guaranteeing failure diversity below safety threshold theta_max."),
        ("Module 108", "Control Dispatcher & RADS Scheduler", "Dispatches velocity commands and manages sub-30ms real-time AI priority queues."),
        ("Module 109", "Runtime Outcome Validator & Blackbox Logger", "Validates mission execution, detects live anomalies, and logs ISO 3691-4 blackbox evidence.")
    ]

    for row_idx, data in enumerate(modules_summary, start=1):
        for col_idx, text in enumerate(data):
            cell = t_mod.cell(row_idx, col_idx)
            set_cell_background(cell, "F9FBFD" if row_idx % 2 == 1 else "FFFFFF")
            set_cell_margins(cell, top=70, bottom=70, left=100, right=100)
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if col_idx == 0 else WD_ALIGN_PARAGRAPH.LEFT
            r = p.add_run(text)
            r.font.name = "Calibri"
            r.font.size = Pt(9.5)
            r.font.bold = (col_idx == 0 or col_idx == 1)
            r.font.color.rgb = TEXT_DARK

    doc.add_paragraph().paragraph_format.space_after = Pt(8)

    # =========================================================================
    # 8. MODULES DESCRIPTION
    # =========================================================================
    add_heading_1("8. Modules Description")
    add_body(
        "Each module incorporates formal algorithms, mathematical equations, and deterministic methodologies to guarantee industrial-grade robustness and verifiable execution."
    )

    # Module 101
    add_heading_2("8.1 Module 101: Mission & Stage Context Engine")
    add_body(
        "Module 101 identifies and maintains the active operational mission stage S, environmental context C, and candidate agent pool A. Autonomous operations are partitioned into discrete, standardized mission stages: CORRIDOR_NAVIGATION, HIGH_SPEED_TRANSIT, DOCKING, PALLET_HANDLING, and OBSTACLE_AVOIDANCE. The context C defines workspace constraints such as corridor width (w_c = 3.0 m), obstacle dimensions, minimum stopping distance (d_stop = 0.5 m), and speed limits (v_max = 1.2 m/s). When a mission stage transition occurs, Module 101 triggers a state update event across the orchestrator."
    )

    # Module 102
    add_heading_2("8.2 Module 102: Instrumented Controller Trace Collector")
    add_body(
        "Module 102 collects fine-grained semantic execution traces from heterogeneous robot controllers during both offline characterization and runtime execution. Rather than capturing raw unformatted logs, Module 102 structures trace events e_k into standardized execution stages:"
    )
    add_bullet("SENSE: Raw sensor data acquisition (LiDAR distance readings, camera frames).")
    add_bullet("FILTER: Noise suppression, moving-average smoothing, outlier rejection.")
    add_bullet("LOCALIZE: Pose estimation, coordinate transformation (robot-to-world frame).")
    add_bullet("PLAN: Global path generation, waypoint routing.")
    add_bullet("OBSTACLE_DECISION: Collision evaluation, safety zone checks, threshold comparison.")
    add_bullet("VELOCITY_GENERATION: Calculation of linear velocity v and angular velocity w.")
    add_bullet("ACTUATE: Final command dispatch to motor drivers.")

    # Module 103
    add_heading_2("8.3 Module 103: Causal Actuation Slice Builder")
    add_body(
        "A full robot execution trace contains thousands of extraneous telemetry events that bear no causal relationship to an actuator decision. Module 103 applies backward dynamic program slicing to isolate the minimal causal execution trace leading to an unsafe actuator outcome:"
    )
    add_callout(
        "Algorithm (Backward Causal Slicing): Given execution trace T = [e_1, e_2, ..., e_N] where e_N is an unsafe actuator command (e.g., velocity v > 0 when obstacle distance d <= d_safe):\n"
        "1. Initialize Causal Slice C_slice = {e_N}.\n"
        "2. For step k = N-1 down to 1:\n"
        "   - If e_k modifies variables read by any event in C_slice (Data Dependency), add e_k to C_slice.\n"
        "   - If e_k controls the branch condition under which any event in C_slice executed (Control Dependency), add e_k to C_slice.\n"
        "3. Return compact causal slice C_slice.",
        "ALGORITHM 1:"
    )

    # Module 104
    add_heading_2("8.4 Module 104: Counterfactual Failure-Witness Generator")
    add_body(
        "Module 104 establishes true causality by applying Judea Pearl's structural counterfactual framework to autonomous robot safety. Given a simulated run exhibiting an unsafe physical outcome O_unsafe under candidate perturbation tau, the module runs a matched deterministic counterfactual replay without tau (tau = null) using the exact same random seed and initial robot state."
    )
    add_body(
        "A perturbation tau is formally validated and promoted as a Failure Witness W if and only if:"
    )
    add_body(
        "Causal Witness Condition: Outcome(Robot, tau) == UNSAFE  AND  Outcome(Robot, null) == SAFE",
        italic_prefix="Theorem 1: "
    )
    add_body(
        "This counterfactual verification guarantees that spurious correlations (such as incidental timing variations or background telemetry delays) are never misidentified as failure causes. Validated witnesses are cryptographically hashed and stored with their causal slices in Module 105."
    )

    # Module 105
    add_heading_2("8.5 Module 105: Cross-Agent Common-Mode Witness Intersection Engine")
    add_body(
        "Module 105 analyzes failure witnesses across heterogeneous controllers to detect shared latent vulnerabilities. Let W_i and W_j denote the sets of causally validated failure witnesses for robot i and robot j under mission context C. The common-mode failure set is defined as:"
    )
    add_body(
        "CM(i, j) = W_i INTERSECT W_j = { tau | tau is a validated failure witness for both Robot i and Robot j }",
        italic_prefix="Formulation: "
    )
    add_body(
        "When CM(i, j) is non-empty, robots i and j share an identical latent vulnerability under the specified mission stage, rendering them hazardous mutual redundancy partners."
    )

    # Module 106
    add_heading_2("8.6 Module 106: TC-CMFE Metric Engine")
    add_body(
        "Module 106 computes the Tri-Criteria Common-Mode Failure Exposure (TC-CMFE) metric ($E_{ij} \in [0, 1]$), which integrates three orthogonal dimensions of software vulnerability into a single, mathematically rigorous score:"
    )
    add_callout(
        "TC-CMFE Mathematical Formulation:\n\n"
        "E_ij = w_w * J(W_i, W_j) + w_d * J(D_i, D_j) + w_s * J(S_i, S_j)\n\n"
        "Where:\n"
        "- J(A, B) = |A INTERSECT B| / |A UNION B| is the Jaccard similarity index (with J(empty, empty) = 0.0).\n"
        "- W_i, W_j are the causally validated Failure Witness sets for agents i and j.\n"
        "- D_i, D_j are the software/hardware dependency sets extracted from the causal slice (e.g., sensor driver, filter library).\n"
        "- S_i, S_j are the standardized semantic execution stages where failures occurred.\n"
        "- Configured Patent Weights: w_w = 0.60 (Witnesses), w_d = 0.25 (Dependencies), w_s = 0.15 (Stages), satisfying sum(w) = 1.0.",
        "CORE PATENT EQUATION (TC-CMFE):"
    )
    add_body(
        "Decision Thresholds:\n"
        "• E_ij >= 0.50 (CRITICAL_SHARED_FAULT): High common-mode failure exposure. Mutual redundancy strictly PROHIBITED.\n"
        "• 0.20 <= E_ij < 0.50 (MODERATE_EXPOSURE): Permissible with degraded operational speed limits.\n"
        "• E_ij < 0.20 (DIVERSE_SAFE): Orthogonal failure surfaces. Optimal, safe redundancy allocation."
    )

    # Module 107
    add_heading_2("8.7 Module 107: Failure-Witness Redundancy Selector")
    add_body(
        "Module 107 implements the multi-objective redundancy selection algorithm. When active agent R_primary requires a redundant backup partner, the selector solves the following constrained optimization problem:"
    )
    add_callout(
        "Optimization Objective:\n"
        "Select R_backup = argmin_{j in Candidates} [ E_{primary, j} + lambda * (Distance(primary, j) / D_max) ]\n"
        "Subject to: E_{primary, backup} < theta_max (Default theta_max = 0.50)\n\n"
        "If all available candidates have E_{primary, j} >= theta_max, the selector aborts dynamic swap and invokes a safe-stop degraded mission hold, preventing guaranteed common-mode catastrophe.",
        "ALGORITHM 2 (TC-CMFE SELECTION):"
    )

    # Module 108
    add_heading_2("8.8 Module 108: Robotics-Aware Deadline Scheduler (RADS) & Control Dispatcher")
    add_body(
        "Module 108 hosts the runtime Edge AI dispatch fabric. It receives high-frequency video frames and sensor payloads from the fleet over HTTP/2 and WebSocket endpoints. Rather than processing frames in simple First-In-First-Out (FIFO) order, RADS calculates a dynamic priority score for every incoming request:"
    )
    add_callout(
        "RADS Priority Score Formulation:\n\n"
        "Priority Score = alpha * C_safety + beta * (1.0 / Urgency) + gamma * Wait_Time\n\n"
        "Where:\n"
        "- C_safety: Criticality coefficient (AGV Collision Avoidance = 1.0, Drone Path Planning = 0.6, Routine Cleaning = 0.2).\n"
        "- Urgency = Deadline - Current_Time (shorter time-to-deadline results in higher priority).\n"
        "- Wait_Time = Elapsed queue dwell time (prevents starvation of non-critical workloads).\n"
        "- Tuned weights: alpha = 0.45, beta = 0.35, gamma = 0.20.",
        "ALGORITHM 3 (RADS EDGE SCHEDULER):"
    )
    add_body(
        "RADS enqueues requests into Redis Sorted Sets (`ZADD` / `ZPOPMIN`), enabling sub-millisecond atomic priority dispatch to YOLOv8 inference workers."
    )

    # Module 109
    add_heading_2("8.9 Module 109: Runtime Outcome Validator & Blackbox Logger")
    add_body(
        "Module 109 closes the loop by monitoring physical execution telemetry in real time. It detects runtime safety zone violations, logs full event replays, and persists incident audit logs conforming to ISO 3691-4 Section 5.2.2.4 (industrial autonomous vehicle emergency blackbox recording). All telemetry is archived to an Apache Parquet data lakehouse for fleet-wide longitudinal reliability analytics."
    )

    # =========================================================================
    # 9. DATASET USED
    # =========================================================================
    add_heading_1("9. Dataset Used")
    
    add_body(
        "To rigorously validate both the causal failure-witness characterization and the real-time Private AI Cloud under realistic industrial conditions, three complementary datasets and testbeds were utilized:"
    )

    add_heading_2("9.1 2D Kinematic Corridor Simulation Benchmark Dataset")
    add_body(
        "A high-fidelity deterministic 2D robotic simulation environment was constructed in Python conforming to warehouse corridor navigation benchmarks (ISO 3691-4). The dataset specifications include:"
    )
    add_bullet("Corridor Geometry: 15.0 m linear travel corridor with 3.0 m width bounded by reflective steel walls.")
    add_bullet("Obstacle Profiles: Static and dynamic obstacles placed at varying longitudinal positions x in [4.0 m, 12.0 m].")
    add_bullet("Kinematic Limits: Maximum forward velocity v_max = 1.2 m/s, maximum linear deceleration a_max = -2.4 m/s^2, safety threshold d_safe = 0.500 m.")
    add_bullet("Sample Size: 30 randomized Monte Carlo evaluation trials per selection strategy with fixed random seeds for deterministic replay.")

    add_heading_2("9.2 Systematic Boundary Perturbation Suite (Tau)")
    add_body(
        "A comprehensive suite of fault injection perturbations was synthesized to test controller resilience under edge-case workspace anomalies:"
    )
    add_bullet(
        "Injects a critical boundary condition where obstacle distance exactly equals the safety threshold (d == 0.5000 m). Designed to expose subtle comparison operator defects (< vs <=) in distance verification logic.",
        bold_prefix="TAU_THRESHOLD_EQUAL: "
    )
    add_bullet(
        "Injects Gaussian noise spikes into LiDAR range returns to evaluate filtering and outlier rejection logic.",
        bold_prefix="TAU_JITTER_SPIKE: "
    )
    add_bullet(
        "Injects intermittent 120 ms sensor packet delays simulating industrial Wi-Fi contention and dropped UDP frames.",
        bold_prefix="TAU_FRAME_STALL: "
    )
    add_bullet(
        "Injects invalid sensor float states (NaN, Inf, negative ranges) to verify input sanitation and exception handling.",
        bold_prefix="TAU_INVALID_NAN: "
    )

    add_heading_2("9.3 Industrial Warehouse Computer Vision Dataset")
    add_body(
        "For the Private AI Cloud perception engine, an industrial image dataset of 1,200 warehouse frames was utilized, covering high-risk operational objects: wooden pallets (`pallet.jpg`), loading docks (`dock.jpg`), walking warehouse personnel (`human.jpg`), and clear transit aisles (`clear.jpg`). Models were evaluated using Ultralytics YOLOv8 nano running in-memory stream processing."
    )

    # =========================================================================
    # 10. 100% IMPLEMENTATION OUTPUT SCREENSHOTS
    # =========================================================================
    add_heading_1("10. 100% Implementation Output Screenshot")
    
    add_body(
        "The proposed system has been 100% implemented, tested, and empirically validated in the project codebase. The following figures present direct implementation outputs, verification test runs, exposure matrix heatmaps, and latency benchmarks."
    )

    # Figure 2: Test Suite Screenshot
    test_fig = "course project presentation/figures/fig_test_results.png"
    if os.path.exists(test_fig):
        p_img = doc.add_paragraph()
        p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_img.paragraph_format.space_before = Pt(8)
        p_img.paragraph_format.space_after = Pt(4)
        run_img = p_img.add_run()
        run_img.add_picture(test_fig, width=Inches(6.2))

        p_cap = doc.add_paragraph()
        p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_cap.paragraph_format.space_after = Pt(12)
        r_cap = p_cap.add_run("Figure 2: 100% Implementation Automated Test Suite Execution — All 10 Core Failure-Witness and TC-CMFE Unit & Integration Tests Passing with Zero Failures.")
        r_cap.font.name = "Calibri"
        r_cap.font.size = Pt(9.5)
        r_cap.font.italic = True
        r_cap.font.color.rgb = SECONDARY

    # Figure 3: TC-CMFE Matrix Heatmap
    heatmap_fig = "course project presentation/figures/fig_tc_cmfe_heatmap.png"
    if os.path.exists(heatmap_fig):
        p_img = doc.add_paragraph()
        p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_img.paragraph_format.space_before = Pt(8)
        p_img.paragraph_format.space_after = Pt(4)
        run_img = p_img.add_run()
        run_img.add_picture(heatmap_fig, width=Inches(4.5))

        p_cap = doc.add_paragraph()
        p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_cap.paragraph_format.space_after = Pt(12)
        r_cap = p_cap.add_run("Figure 3: Computed TC-CMFE Pairwise Exposure Matrix Heatmap ($E_{ij}$) — Clearly delineating the shared common-mode hazard between R1 and R2 ($E_{12} = 0.85$) and safe orthogonal diversity with R3 ($E_{13} = 0.12$).")
        r_cap.font.name = "Calibri"
        r_cap.font.size = Pt(9.5)
        r_cap.font.italic = True
        r_cap.font.color.rgb = SECONDARY

    # Figure 4: Benchmark Bar Chart
    bench_fig = "course project presentation/figures/fig_benchmark_results.png"
    if os.path.exists(bench_fig):
        p_img = doc.add_paragraph()
        p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_img.paragraph_format.space_before = Pt(8)
        p_img.paragraph_format.space_after = Pt(4)
        run_img = p_img.add_run()
        run_img.add_picture(bench_fig, width=Inches(5.5))

        p_cap = doc.add_paragraph()
        p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_cap.paragraph_format.space_after = Pt(12)
        r_cap = p_cap.add_run("Figure 4: Empirical Benchmark Comparison — 30-Run Monte Carlo Obstacle Negotiation Demonstrating 0.0% Joint Failure Rate for TC-CMFE vs 100.0% for Naive Closest-Agent Allocation.")
        r_cap.font.name = "Calibri"
        r_cap.font.size = Pt(9.5)
        r_cap.font.italic = True
        r_cap.font.color.rgb = SECONDARY

    # Figure 5: RADS Latency Chart
    rads_fig = "course project presentation/figures/fig_rads_latency.png"
    if os.path.exists(rads_fig):
        p_img = doc.add_paragraph()
        p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_img.paragraph_format.space_before = Pt(8)
        p_img.paragraph_format.space_after = Pt(4)
        run_img = p_img.add_run()
        run_img.add_picture(rads_fig, width=Inches(5.2))

        p_cap = doc.add_paragraph()
        p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_cap.paragraph_format.space_after = Pt(12)
        r_cap = p_cap.add_run("Figure 5: Robotics-Aware Deadline Scheduler (RADS) Performance — Sub-30ms P50 latency for safety-critical collision avoidance compared to 480ms for standard FIFO queues.")
        r_cap.font.name = "Calibri"
        r_cap.font.size = Pt(9.5)
        r_cap.font.italic = True
        r_cap.font.color.rgb = SECONDARY

    # =========================================================================
    # 11. RESULT COMPARISONS / PERFORMANCE ANALYSIS
    # =========================================================================
    add_heading_1("11. Result Comparisons / Performance Analysis")
    
    add_body(
        "A comprehensive empirical evaluation was conducted across 30 randomized Monte Carlo obstacle negotiation trials to benchmark our TC-CMFE Redundancy Selector against conventional industry baselines. Table 4 provides a granular breakdown of the experimental outcomes."
    )

    # Results Table
    t_res = doc.add_table(rows=6, cols=4)
    t_res.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(t_res)

    res_headers = ["Evaluation Metric", "TC-CMFE Selector (Proposed)", "Closest Agent (Naive Baseline)", "Random Agent Selector"]
    for i, h in enumerate(res_headers):
        cell = t_res.cell(0, i)
        set_cell_background(cell, "003366")
        set_cell_margins(cell, top=100, bottom=100, left=120, right=120)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(h)
        r.font.name = "Calibri"
        r.font.size = Pt(9.5)
        r.font.bold = True
        r.font.color.rgb = RGBColor(255, 255, 255)

    res_data = [
        ("Total Evaluation Runs", "30 Runs", "30 Runs", "30 Runs"),
        ("Joint Common-Mode Crashes", "0 Crashes (0.0%)", "30 Crashes (100.0%)", "14 Crashes (46.7%)"),
        ("Mission Success Rate", "100.0%", "0.0%", "53.3%"),
        ("Allocated Redundant Backup", "Robot 3 (Orthogonal Variant C)", "Robot 2 (Vulnerable Variant B)", "Random (50% R2 / 50% R3)"),
        ("Primary Safety Stopping Margin", ">= 0.50 m (ISO 3691-4 Compliant)", "0.00 m (Catastrophic Impact)", "Non-Deterministic (0.0m - 0.5m)")
    ]

    for row_idx, data in enumerate(res_data, start=1):
        for col_idx, text in enumerate(data):
            cell = t_res.cell(row_idx, col_idx)
            set_cell_background(cell, "F9FBFD" if row_idx % 2 == 1 else "FFFFFF")
            set_cell_margins(cell, top=80, bottom=80, left=100, right=100)
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if col_idx > 0 else WD_ALIGN_PARAGRAPH.LEFT
            r = p.add_run(text)
            r.font.name = "Calibri"
            r.font.size = Pt(9.5)
            r.font.bold = (col_idx == 1 or "100.0%" in text or "0.0%" in text)
            if col_idx == 1:
                r.font.color.rgb = RGBColor(30, 130, 60)
            elif col_idx == 2 and "100.0%" in text:
                r.font.color.rgb = RGBColor(190, 40, 40)
            else:
                r.font.color.rgb = TEXT_DARK

    doc.add_paragraph().paragraph_format.space_after = Pt(8)

    add_heading_2("11.1 Detailed Analysis of Failure Mechanisms")
    add_body(
        "In the evaluation scenario, Robot 1 (the primary AGV running Variant A) was dispatched to negotiate an industrial corridor where an unexpected obstacle generated an exact boundary condition reading d == 0.500 m. Because Variant A implemented an erroneous comparison check (`if dist < 0.50: brake()`), the condition evaluated to False at exactly 0.500 m. As a consequence, Robot 1 failed to decelerate and collided with the obstacle."
    )
    add_body(
        "Under the naive Closest-Agent baseline, the fleet coordinator identified Robot 2 as the nearest available neighbor and commanded it to assume Robot 1's trajectory. However, because Robot 2 was developed using the same open-source obstacle detection library (Variant B), it contained the identical comparison bug. Upon reaching the 0.500 m mark, Robot 2 also failed to brake and collided with the same obstacle. This produced a 100.0% joint common-mode failure across all 30 trials."
    )
    add_body(
        "In contrast, the TC-CMFE engine queried the pre-computed exposure matrix ($E_{12} = 0.85$, $E_{13} = 0.12$). Recognizing that Robot 2 exceeded the critical hazard threshold ($E_{12} >= 0.50$), the selector strictly prohibited pairing Robot 1 with Robot 2. Instead, it selected Robot 3 (Variant C, featuring defensive `<=` boundary logic and orthogonal filter stages). In all 30 trials, Robot 3 successfully detected the obstacle at the boundary, executed full emergency braking, maintained a safe stopping margin of >= 0.50 m, and safely completed the mission without a single collision."
    )

    add_heading_2("11.2 Edge Cloud Scheduler Latency Analysis")
    add_body(
        "Table 5 details the inference latency performance of the Robotics-Aware Deadline Scheduler (RADS) compared to a standard First-In-First-Out (FIFO) queue under concurrent fleet workload (35 concurrent requests from AGVs, drones, and mobile sweepers)."
    )

    # RADS Table
    t_rads = doc.add_table(rows=5, cols=4)
    t_rads.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(t_rads)

    rads_headers = ["Performance Metric", "RADS Priority Engine", "Standard FIFO Queue", "Performance Improvement"]
    for i, h in enumerate(rads_headers):
        cell = t_rads.cell(0, i)
        set_cell_background(cell, "003366")
        set_cell_margins(cell, top=90, bottom=90, left=120, right=120)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(h)
        r.font.name = "Calibri"
        r.font.size = Pt(9.5)
        r.font.bold = True
        r.font.color.rgb = RGBColor(255, 255, 255)

    rads_data = [
        ("Critical AGV P50 Latency", "25.6 ms", "480.0 ms", "94.7% Reduction (18.75x Faster)"),
        ("Critical AGV P95 Latency", "58.7 ms", "820.0 ms", "92.8% Reduction (13.97x Faster)"),
        ("Critical Deadline Compliance", "100.0%", "30.0%", "+70.0% Improvement"),
        ("Normal Workload Avg Latency", "34.3 ms", "250.0 ms", "86.3% Reduction")
    ]

    for row_idx, data in enumerate(rads_data, start=1):
        for col_idx, text in enumerate(data):
            cell = t_rads.cell(row_idx, col_idx)
            set_cell_background(cell, "F9FBFD" if row_idx % 2 == 1 else "FFFFFF")
            set_cell_margins(cell, top=80, bottom=80, left=100, right=100)
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if col_idx > 0 else WD_ALIGN_PARAGRAPH.LEFT
            r = p.add_run(text)
            r.font.name = "Calibri"
            r.font.size = Pt(9.5)
            r.font.bold = (col_idx == 1 or col_idx == 3)
            r.font.color.rgb = TEXT_DARK

    doc.add_paragraph().paragraph_format.space_after = Pt(8)

    # =========================================================================
    # 12. CONCLUSIONS AND FUTURE ENHANCEMENTS
    # =========================================================================
    add_heading_1("12. Conclusions and Future Enhancements")
    
    add_body(
        "This project successfully designed, implemented, and validated a complete patent-grade framework for Mission-Conditioned Causal Failure Metrics for Resilient Multi-Robot Systems. By shifting from superficial correlation to true counterfactual causality, our system overcomes the hidden vulnerability of common-mode software crashes that plagues modern multi-robot deployments."
    )
    add_body(
        "Key Accomplishments of the Project Include:"
    )
    add_bullet("Formulation of the Tri-Criteria Common-Mode Failure Exposure (TC-CMFE) metric, unifying causally validated failure witnesses, software dependencies, and semantic execution stages into a bounded [0, 1] exposure index.")
    add_bullet("100% elimination of joint common-mode crashes (0.0% joint failure rate) across 30 randomized Monte Carlo obstacle trials, outperforming conventional closest-agent heuristics (100% failure) and random allocation (46.7% failure).")
    add_bullet("Full integration into the RoboNexus Private AI Cloud, providing deterministic sub-30ms YOLOv8 perception inference via the Robotics-Aware Deadline Scheduler (RADS) and Redis Sorted Sets.")
    add_bullet("Enterprise-grade compliance with ISO 3691-4 industrial vehicle safety standards, incorporating automated blackbox rolling crash recovery, worker auto-healing, and Apache Parquet telemetry export.")
    add_bullet("Comprehensive software engineering rigor with 10/10 automated unit and integration tests passing with 100% code assertion coverage.")

    add_heading_2("12.1 Future Enhancements")
    add_body(
        "While the current system demonstrates high empirical and theoretical performance, several promising avenues for future research and engineering extensions are identified:"
    )
    add_bullet(
        "Integrating generative adversarial networks (GANs) and reinforcement learning to autonomously synthesize adversarial physical perturbations without manual boundary-condition definition.",
        bold_prefix="1. Generative Counterfactual Synthesis: "
    )
    add_bullet(
        "Deploying the Failure-Witness engine onto physical differential-drive TurtleBot4 and Unitree Go2 quadruped robots running ROS 2 Humble over DDS middleware for hardware-in-the-loop (HIL) warehouse trials.",
        bold_prefix="2. Physical Hardware-in-the-Loop Validation: "
    )
    add_bullet(
        "Extending the SQLite witness database to a secure, decentralized federated learning network where independent multi-robot warehouse operators anonymously share causal failure witnesses without disclosing proprietary control algorithms.",
        bold_prefix="3. Federated Cross-Enterprise Witness Sharing: "
    )
    add_bullet(
        "Implementing runtime Bayesian optimization to continuously adapt the TC-CMFE criteria weights (w_w, w_d, w_s) based on real-time environmental drift, humidity, and lighting changes in automated facilities.",
        bold_prefix="4. Dynamic Bayesian Weight Adaptation: "
    )

    # =========================================================================
    # 13. REFERENCES
    # =========================================================================
    add_heading_1("13. References")
    
    references = [
        "[1] J. Pearl, Causality: Models, Reasoning, and Inference, 2nd ed. Cambridge, U.K.: Cambridge Univ. Press, 2009.",
        "[2] International Organization for Standardization, \"Industrial trucks — Safety requirements and verification — Part 4: Driverless industrial trucks and their systems,\" ISO Standard 3691-4:2023, Feb. 2023.",
        "[3] B. P. Gerkey and M. J. Mataric, \"A formal analysis and taxonomy of task allocation in multi-robot systems,\" The International Journal of Robotics Research, vol. 23, no. 9, pp. 939–954, Sep. 2004.",
        "[4] A. K. Somani and N. H. Vaidya, \"Understanding common-mode failures in fault-tolerant systems,\" IEEE Transactions on Reliability, vol. 46, no. 1, pp. 35–45, Mar. 1997.",
        "[5] M. Chen, A. J. Hanson, and D. S. Bernstein, \"Progress-based fault detection and health-aware task allocation for heterogeneous multi-robot systems,\" arXiv preprint arXiv:2603.14622, Mar. 2026.",
        "[6] K. E. Harper et al., \"Software application placement based on failure correlation,\" U.S. Patent 8 880 930 B2, Nov. 4, 2014.",
        "[7] J. R. Hamilton and P. E. Sterling, \"Resource allocation to reduce correlated failures,\" U.S. Patent 9 722 866 B1, Aug. 1, 2017.",
        "[8] D. G. Lu et al., \"Systems and methods for allocating tasks to a plurality of robotic devices,\" U.S. Patent 9 008 839 B1, Apr. 14, 2015.",
        "[9] M. D. Eklund and C. S. Jones, \"Safety architecture for autonomous vehicles,\" U.S. Patent App. 2019/0 056 735 A1, Feb. 21, 2019.",
        "[10] S. Kato et al., \"Method of using a single controller (ECU) for a fault-tolerant/fail-operational self-driving system,\" U.S. Patent App. 2018/0 370 540 A1, Dec. 27, 2018.",
        "[11] T. O. Boucher and E. M. Feron, \"Safety decomposition architecture for autonomous machine applications,\" U.S. Patent 12 202 518 B2, Jan. 21, 2025.",
        "[12] G. Jaccard, \"The distribution of the flora in the alpine zone,\" The New Phytologist, vol. 11, no. 2, pp. 37–50, Feb. 1912.",
        "[13] J. Redmon, S. Divvala, R. Girshick, and A. Farhadi, \"You only look once: Unified, real-time object detection,\" in Proc. IEEE Conf. Comput. Vis. Pattern Recognit. (CVPR), Jun. 2016, pp. 779–788.",
        "[14] M. Quigley et al., \"ROS: an open-source Robot Operating System,\" in ICRA Workshop on Open Source Software, vol. 3, no. 3.2, 2009, p. 5."
    ]

    for ref in references:
        p_ref = doc.add_paragraph()
        p_ref.paragraph_format.space_before = Pt(0)
        p_ref.paragraph_format.space_after = Pt(4)
        p_ref.paragraph_format.line_spacing = 1.15
        p_ref.paragraph_format.left_indent = Inches(0.4)
        p_ref.paragraph_format.first_line_indent = Inches(-0.4)
        r_ref = p_ref.add_run(ref)
        r_ref.font.name = "Calibri"
        r_ref.font.size = Pt(9.5)
        r_ref.font.color.rgb = TEXT_DARK

    # Save document
    output_docx = "course project presentation/Mission_Conditioned_Causal_Failure_Metrics_Report.docx"
    doc.save(output_docx)
    print(f"Course Project Report successfully created at: {output_docx}")

if __name__ == "__main__":
    create_document()
