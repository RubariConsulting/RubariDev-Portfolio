from __future__ import annotations

from typing import Dict

# NOTE:
# - Templates call `t("Some key")` (single arg) via the wrapper injected in app context.
# - Core translator here accepts (key, lang) and is called by that wrapper.
# - This file also tries a few safe "key normalization" fallbacks to reduce
#   missed translations caused by curly quotes / dashes / spacing differences.

TRANSLATIONS: Dict[str, Dict[str, str]] = {
    "en": {
        # Global / UI
        "Language": "Language",
        "English": "English",
        "French": "French",
        "Sign in": "Sign in",
        "Create account": "Create account",
        "Username": "Username",
        "Password": "Password",
        "Show": "Show",
        "Hide": "Hide",
        "Cancel": "Cancel",
        "Register a new account": "Register a new account",

        # Marketing base.html
        "ChurchOps": "ChurchOps",
        "ChurchOps home": "ChurchOps home",
        "Primary navigation": "Primary navigation",
        "Features": "Features",
        "Pricing": "Pricing",
        "About": "About",
        "Early access": "Early access",
        "Go to dashboard": "Go to dashboard",
        "Request early access": "Request early access",
        "A modern church operations platform built to bring clarity, structure, documentation, and reliable execution to ministry teams.": (
            "A modern church operations platform built to bring clarity, structure, documentation, and reliable execution to ministry teams."
        ),
        "Built by": "Built by",
        "Rubari Consulting Ltd.": "Rubari Consulting Ltd.",
        "Product": "Product",
        "Documentation": "Documentation",
        "Company": "Company",
        "Contact": "Contact",
        "Legal": "Legal",
        "Privacy": "Privacy",
        "Terms": "Terms",
        "All rights reserved.": "All rights reserved.",

        # Marketing home.html
        "ChurchOps — Church operations, organized": "ChurchOps — Church operations, organized",
        "CHURCH OPERATIONS • ONE SYSTEM": "CHURCH OPERATIONS • ONE SYSTEM",
        "Church operations, finally organized.": "Church operations, finally organized.",
        "ChurchOps is a simple internal operating system that helps churches organize people, track activities, and support pastoral care — without scattered spreadsheets, paper lists, or missed follow-ups.": (
            "ChurchOps is a simple internal operating system that helps churches organize people, track activities, and support pastoral care — without scattered spreadsheets, paper lists, or missed follow-ups."
        ),
        "See what it includes": "See what it includes",
        "Currently onboarding churches in small batches. Secure. Role-based access. Built for multi-department teams.": (
            "Currently onboarding churches in small batches. Secure. Role-based access. Built for multi-department teams."
        ),
        "Best for:": "Best for:",
        "Pastors, admin teams, HODs, ministers, and volunteers who need clarity and follow-through.": (
            "Pastors, admin teams, HODs, ministers, and volunteers who need clarity and follow-through."
        ),
        "ChurchOps dashboard preview": "ChurchOps dashboard preview",
        "ChurchOps dashboard showing people, tasks, finance, and reporting": (
            "ChurchOps dashboard showing people, tasks, finance, and reporting"
        ),
        "Stop juggling tools.": "Stop juggling tools.",
        "Replace scattered spreadsheets, chats, and paper lists with one shared system your team can trust.": (
            "Replace scattered spreadsheets, chats, and paper lists with one shared system your team can trust."
        ),
        "Stay aligned as a team.": "Stay aligned as a team.",
        "Clear owners, clear status, clear next steps — so nothing gets lost between departments.": (
            "Clear owners, clear status, clear next steps — so nothing gets lost between departments."
        ),
        "Get visibility, fast.": "Get visibility, fast.",
        "See what’s happening this week across the church — and what still needs attention.": (
            "See what’s happening this week across the church — and what still needs attention."
        ),
        "Built for real church leadership teams": "Built for real church leadership teams",
        "Designed around how churches actually run week to week — with clear roles and clear access.": (
            "Designed around how churches actually run week to week — with clear roles and clear access."
        ),
        "Pastors": "Pastors",
        "Leadership oversight and pastoral care visibility, without chasing updates.": (
            "Leadership oversight and pastoral care visibility, without chasing updates."
        ),
        "Church Admin": "Church Admin",
        "Structured records, attendance tracking, and reporting that reduces admin stress.": (
            "Structured records, attendance tracking, and reporting that reduces admin stress."
        ),
        "HODs & Ministry Leaders": "HODs & Ministry Leaders",
        "Role-based access to approved areas only — so leaders can execute without confusion.": (
            "Role-based access to approved areas only — so leaders can execute without confusion."
        ),
        "What ChurchOps helps you do": "What ChurchOps helps you do",
        "Outcomes that bring calm, clarity, and follow-through across your church.": (
            "Outcomes that bring calm, clarity, and follow-through across your church."
        ),
        "Keep an accurate directory": "Keep an accurate directory",
        "Know who is in your church — organized, searchable, and easy to maintain.": (
            "Know who is in your church — organized, searchable, and easy to maintain."
        ),
        "Track attendance without manual collation": "Track attendance without manual collation",
        "Capture attendance consistently and reduce spreadsheet fatigue.": (
            "Capture attendance consistently and reduce spreadsheet fatigue."
        ),
        "Support pastoral care with follow-through": "Support pastoral care with follow-through",
        "Reduce missed follow-ups by keeping operations, tasks, and people in one place.": (
            "Reduce missed follow-ups by keeping operations, tasks, and people in one place."
        ),
        "What’s included (MVP)": "What’s included (MVP)",
        "A working foundation you can build on — shaped by real church workflows.": (
            "A working foundation you can build on — shaped by real church workflows."
        ),
        "People": "People",
        "People Directory": "People Directory",
        "Members, departments, contacts — organized, searchable, and easy to maintain.": (
            "Members, departments, contacts — organized, searchable, and easy to maintain."
        ),
        "Insights": "Insights",
        "Attendance & Reporting": "Attendance & Reporting",
        "Track services and groups, spot trends, and reduce spreadsheet fatigue.": (
            "Track services and groups, spot trends, and reduce spreadsheet fatigue."
        ),
        "Execution": "Execution",
        "Tasks & Action Items": "Tasks & Action Items",
        "Assign work, track progress, and close loops with simple accountability.": (
            "Assign work, track progress, and close loops with simple accountability."
        ),
        "Planning": "Planning",
        "Events & Calendar": "Events & Calendar",
        "Plan services and activities with clarity the whole team can follow.": (
            "Plan services and activities with clarity the whole team can follow."
        ),
        "Stewardship": "Stewardship",
        "Finance Tracking": "Finance Tracking",
        "Offerings, expenses, and reporting designed for transparency and trust.": (
            "Offerings, expenses, and reporting designed for transparency and trust."
        ),
        "Docs": "Docs",
        "Store policies, SOPs, runbooks, and internal knowledge — with role-based and department restrictions.": (
            "Store policies, SOPs, runbooks, and internal knowledge — with role-based and department restrictions."
        ),
        "How it works": "How it works",
        "Simple setup. Clear roles. Reliable execution every week.": (
            "Simple setup. Clear roles. Reliable execution every week."
        ),
        "Set up your structure": "Set up your structure",
        "Create departments, roles, and access aligned to how your church already functions.": (
            "Create departments, roles, and access aligned to how your church already functions."
        ),
        "Invite your team": "Invite your team",
        "Admins, pastors, HODs, ministers — everyone sees what they need, nothing more.": (
            "Admins, pastors, HODs, ministers — everyone sees what they need, nothing more."
        ),
        "Run weekly operations": "Run weekly operations",
        "Attendance, tasks, events, and reporting in one consistent workflow.": (
            "Attendance, tasks, events, and reporting in one consistent workflow."
        ),
        "Why ChurchOps exists": "Why ChurchOps exists",
        "Because churches deserve tools that respect their structure, values, and pace.": (
            "Because churches deserve tools that respect their structure, values, and pace."
        ),
        "Role-based access": "Role-based access",
        "Protect sensitive information while giving each leader the tools they need.": (
            "Protect sensitive information while giving each leader the tools they need."
        ),
        "Department-ready": "Department-ready",
        "Works across units — media, choir, ushering, welfare, children’s church, and more.": (
            "Works across units — media, choir, ushering, welfare, children’s church, and more."
        ),
        "Built for calm execution": "Built for calm execution",
        "Less chasing people. More follow-through. More peace of mind.": (
            "Less chasing people. More follow-through. More peace of mind."
        ),
        "Get early access to ChurchOps": "Get early access to ChurchOps",
        "We’ll walk you through setup and answer your questions. No pressure — just clarity.": (
            "We’ll walk you through setup and answer your questions. No pressure — just clarity."
        ),
        "Onboarding churches in small batches.": "Onboarding churches in small batches.",

        # Marketing features.html
        "Your church’s operating hub that's built for ministry teams.": "Your church’s operating hub that's built for ministry teams.",
        "ChurchOps brings your people, planning, stewardship, volunteers, documentation, and reporting into one reliable system so leaders lead, teams execute, and nothing falls through the cracks.": (
            "ChurchOps brings your people, planning, stewardship, volunteers, documentation, and reporting into one reliable system so leaders lead, teams execute, and nothing falls through the cracks."
        ),
        "Request a demo": "Request a demo",
        "Talk to us": "Talk to us",
        "Secure. Role-based access. Designed for multi-department teams.": "Secure. Role-based access. Designed for multi-department teams.",
        "Everything your church needs in one system": "Everything your church needs in one system",
        "Operations, stewardship, people, and reporting that's designed to work together.": (
            "Operations, stewardship, people, and reporting that's designed to work together."
        ),
        "Volunteer & Team Oversight": "Volunteer & Team Oversight",
        "Know who is serving where, what’s pending, and what needs follow-up.": (
            "Know who is serving where, what’s pending, and what needs follow-up."
        ),
        "Dashboards & Reporting": "Dashboards & Reporting",
        "Visibility across departments without chasing people for updates.": (
            "Visibility across departments without chasing people for updates."
        ),
        "Collections": "Collections",
        "Track offerings in a consistent format built for transparency.": (
            "Track offerings in a consistent format built for transparency."
        ),
        "Expenses": "Expenses",
        "Record expenses and keep the operational picture complete.": (
            "Record expenses and keep the operational picture complete."
        ),
        "Policies, SOPs, and runbooks in one place — with department-based visibility when needed.": (
            "Policies, SOPs, and runbooks in one place — with department-based visibility when needed."
        ),
        "Assign work, track progress, and close loops with clear accountability.": (
            "Assign work, track progress, and close loops with clear accountability."
        ),
        "Programs → Action Items → Tasks": "Programs → Action Items → Tasks",
        "Break church operations into structured work: goals, actionable cards, and trackable tasks.": (
            "Break church operations into structured work: goals, actionable cards, and trackable tasks."
        ),
        "Clear owners & departments": "Clear owners & departments",
        "Know who is responsible, what team owns it, and what’s blocking progress.": (
            "Know who is responsible, what team owns it, and what’s blocking progress."
        ),
        "Simple boards that move": "Simple boards that move",
        "Drag-and-drop status updates help teams keep work flowing without messy spreadsheets.": (
            "Drag-and-drop status updates help teams keep work flowing without messy spreadsheets."
        ),
        "Plan the year, organize the week, and keep every department aligned.": (
            "Plan the year, organize the week, and keep every department aligned."
        ),
        "Programs that match your calendar": "Programs that match your calendar",
        "Build annual or quarterly programs and keep the church aligned around them.": (
            "Build annual or quarterly programs and keep the church aligned around them."
        ),
        "Repeatable weekly rhythm": "Repeatable weekly rhythm",
        "Standardize recurring operations so nothing gets reinvented every week.": (
            "Standardize recurring operations so nothing gets reinvented every week."
        ),
        "One plan everyone can follow": "One plan everyone can follow",
        "Pastors, admins, HODs, ministers — each role sees what matters to them.": (
            "Pastors, admins, HODs, ministers — each role sees what matters to them."
        ),
        "Visibility": "Visibility",
        "Know what’s happening across people, work, and stewardship all in one view.": (
            "Know what’s happening across people, work, and stewardship all in one view."
        ),
        "Dashboards that tell the truth": "Dashboards that tell the truth",
        "See what’s active, blocked, and done without chasing updates.": (
            "See what’s active, blocked, and done without chasing updates."
        ),
        "Stewardship with clarity": "Stewardship with clarity",
        "Collections + expenses in one place for transparent reporting.": (
            "Collections + expenses in one place for transparent reporting."
        ),
        "Cleaner handoffs": "Cleaner handoffs",
        "Everyone knows what’s next and who owns it.": "Everyone knows what’s next and who owns it.",
        "Want to see ChurchOps in action?": "Want to see ChurchOps in action?",
        "We’ll tailor the walkthrough to your church structure and priorities.": (
            "We’ll tailor the walkthrough to your church structure and priorities."
        ),
        "No pressure. Just clarity.": "No pressure. Just clarity.",

        # Marketing about.html
        "Built for real church operations.": "Built for real church operations.",
        "ChurchOps helps church teams run weekly ministry work with clarity, structure, and accountability without the chaos of scattered spreadsheets, chats, and disconnected tools.": (
            "ChurchOps helps church teams run weekly ministry work with clarity, structure, and accountability without the chaos of scattered spreadsheets, chats, and disconnected tools."
        ),
        "Explore features": "Explore features",
        "One home for operations": "One home for operations",
        "People, tasks, programs, schedules, and reporting.": "People, tasks, programs, schedules, and reporting.",
        "Built for teams": "Built for teams",
        "Role-based access for pastors, admins, HODs, and ministers.": (
            "Role-based access for pastors, admins, HODs, and ministers."
        ),
        "Designed for the weekly rhythm": "Designed for the weekly rhythm",
        "Plan, execute, track, and follow through every week.": "Plan, execute, track, and follow through every week.",
        "What you get": "What you get",
        "Clarity:": "Clarity:",
        "who is doing what, by when.": "who is doing what, by when.",
        "Accountability:": "Accountability:",
        "action items and task rollups that reflect reality.": "action items and task rollups that reflect reality.",
        "Consistency:": "Consistency:",
        "repeatable weekly workflows for teams.": "repeatable weekly workflows for teams.",
        "Visibility:": "Visibility:",
        "leaders see what’s happening across departments.": "leaders see what’s happening across departments.",
        "Principles we build with": "Principles we build with",
        "Practical, secure, and designed for real-world church teams.": (
            "Practical, secure, and designed for real-world church teams."
        ),
        "Practical": "Practical",
        "Simple by default": "Simple by default",
        "Fast to learn, easy to use, and built around real church workflows.": (
            "Fast to learn, easy to use, and built around real church workflows."
        ),
        "Secure": "Secure",
        "People see what they need and nothing they shouldn’t.": (
            "People see what they need and nothing they shouldn’t."
        ),
        "Reliable": "Reliable",
        "Designed to execute": "Designed to execute",
        "Tasks, follow-through, and rollups that support accountability.": (
            "Tasks, follow-through, and rollups that support accountability."
        ),
        "Want to see it in action?": "Want to see it in action?",
        "Tell us what you’re trying to manage and we’ll walk you through a demo.": (
            "Tell us what you’re trying to manage and we’ll walk you through a demo."
        ),

        # Marketing contact.html
        "Request Early Access": "Request Early Access",
        "We’re onboarding churches in small batches. Share a few details and we’ll follow up with next steps within 24–48 hours.": (
            "We’re onboarding churches in small batches. Share a few details and we’ll follow up with next steps within 24–48 hours."
        ),
        "What you can expect": "What you can expect",
        "Guided setup": "Guided setup",
        "We’ll help you structure departments, roles, and access to match how your church operates.": (
            "We’ll help you structure departments, roles, and access to match how your church operates."
        ),
        "Feedback-driven improvement": "Feedback-driven improvement",
        "Your input helps shape the next modules and refinements.": (
            "Your input helps shape the next modules and refinements."
        ),
        "Prefer email? Contact": "Prefer email? Contact",
        "and we’ll follow up.": "and we’ll follow up.",
        "✅ Thanks! Your request has been received. We’ll reach out within 24–48 hours.": (
            "✅ Thanks! Your request has been received. We’ll reach out within 24–48 hours."
        ),
        "Book a 20-min walkthrough": "Book a 20-min walkthrough",
        "Back to ChurchOps website": "Back to ChurchOps website",
        "Tell us about your church": "Tell us about your church",
        "Share a few details so we can onboard you smoothly.": (
            "Share a few details so we can onboard you smoothly."
        ),
        "Church Name *": "Church Name *",
        "Church name": "Church name",
        "Your Name *": "Your Name *",
        "Your name": "Your name",
        "Your Role *": "Your Role *",
        "Select a role": "Select a role",
        "Pastor": "Pastor",
        "Administrator": "Administrator",
        "Ministry Leader": "Ministry Leader",
        "Head of Department": "Head of Department",
        "Other": "Other",
        "Email *": "Email *",
        "Phone (optional)": "Phone (optional)",
        "Approximate Church Size (optional)": "Approximate Church Size (optional)",
        "What would you like ChurchOps to help with? (optional)": (
            "What would you like ChurchOps to help with? (optional)"
        ),
        "Attendance tracking, people directory, tasks, events, announcements, finance…": (
            "Attendance tracking, people directory, tasks, events, announcements, finance…"
        ),
        "No obligation. No pressure. Just a conversation.": "No obligation. No pressure. Just a conversation.",

        # Marketing pricing.html (NEW)
        "Pricing": "Pricing",
        "Simple pricing that scales with your church": "Simple pricing that scales with your church",
        "Start with what you need today. Upgrade when your team grows.": (
            "Start with what you need today. Upgrade when your team grows."
        ),
        "View features": "View features",

        "Starter": "Starter",
        "For small teams getting organized": "For small teams getting organized",
        "Most churches start here": "Most churches start here",
        "Free": "Free",
        "to evaluate": "to evaluate",
        "People directory": "People directory",
        "Basic attendance tracking": "Basic attendance tracking",
        "Tasks & action items": "Tasks & action items",
        "We’ll help you set it up the right way.": "We’ll help you set it up the right way.",

        "Growth": "Growth",
        "For multi-department execution": "For multi-department execution",
        "Recommended": "Recommended",
        "Custom": "Custom",
        "based on size": "based on size",
        "Everything in Starter": "Everything in Starter",
        "Department workflows": "Department workflows",
        "Dashboards & reporting": "Dashboards & reporting",
        "Priority support": "Priority support",
        "We’ll recommend the right plan for your team.": "We’ll recommend the right plan for your team.",

        "Enterprise": "Enterprise",
        "For large churches with governance needs": "For large churches with governance needs",
        "Advanced controls": "Advanced controls",
        "engagement": "engagement",
        "Everything in Growth": "Everything in Growth",
        "Advanced permissions & audit": "Advanced permissions & audit",
        "Dedicated onboarding": "Dedicated onboarding",
        "Custom integrations": "Custom integrations",
        "Request a quote": "Request a quote",
        "Designed for accountability and scale.": "Designed for accountability and scale.",

        "Clear roles & access": "Clear roles & access",
        "Fast onboarding": "Fast onboarding",
        "No chaos, just clarity": "No chaos, just clarity",
        "We guide setup so your workflows work from day one.": "We guide setup so your workflows work from day one.",
        "Run the week with confidence — tasks, attendance, events, and reporting.": (
            "Run the week with confidence — tasks, attendance, events, and reporting."
        ),

        "FAQ": "FAQ",
        "The common questions churches ask before getting started.": (
            "The common questions churches ask before getting started."
        ),
        "Do you offer onboarding help?": "Do you offer onboarding help?",
        "Yes — we’ll help you set up roles, departments, and workflows so ChurchOps fits your real operations.": (
            "Yes — we’ll help you set up roles, departments, and workflows so ChurchOps fits your real operations."
        ),
        "Can we start small and expand later?": "Can we start small and expand later?",
        "Absolutely. Start with core features, then add departments, reporting, and advanced controls as you grow.": (
            "Absolutely. Start with core features, then add departments, reporting, and advanced controls as you grow."
        ),
        "Is ChurchOps secure?": "Is ChurchOps secure?",
        "ChurchOps is built around role-based access and controlled visibility, so sensitive information stays protected.": (
            "ChurchOps is built around role-based access and controlled visibility, so sensitive information stays protected."
        ),
        "How do we get a quote?": "How do we get a quote?",
        "Use the demo request form and tell us your church size and what you want to manage — we’ll respond quickly.": (
            "Use the demo request form and tell us your church size and what you want to manage — we’ll respond quickly."
        ),
        "Want a plan that fits your church?": "Want a plan that fits your church?",
        "We’ll recommend the simplest setup that solves your real weekly needs.": (
            "We’ll recommend the simplest setup that solves your real weekly needs."
        ),
                # --- Marketing company.html ---
        "Product ownership": "Product ownership",
        "is a product of": "is a product of",
        "About Rubari Consulting": "About Rubari Consulting",
        "ChurchOps is a product built to help churches run smoothly, protect sensitive information, and support pastoral care.": (
            "ChurchOps is a product built to help churches run smoothly, protect sensitive information, and support pastoral care."
        ),
        "Rubari Consulting builds practical digital tools that help organizations operate better — with strong focus on usability, security, automation, and real-world adoption.": (
            "Rubari Consulting builds practical digital tools that help organizations operate better — with strong focus on usability, security, automation, and real-world adoption."
        ),
        "Website:": "Website:",
        "Founder:": "Founder:",
        "Based in:": "Based in:",
        "Visit Rubari Consulting": "Visit Rubari Consulting",

        # --- Marketing privacy.html ---
        "Privacy Policy": "Privacy Policy",
        "ChurchOps is designed to protect sensitive church information. This policy explains what we collect, how we use it, and how we keep it secure.": (
            "ChurchOps is designed to protect sensitive church information. This policy explains what we collect, how we use it, and how we keep it secure."
        ),
        "1. What ChurchOps stores": "1. What ChurchOps stores",
        "ChurchOps stores the information entered by authorized church leaders, such as member directory details, attendance records, finance records (collections and expenses), tasks, follow-ups, programs, anniversaries, and related operational data.": (
            "ChurchOps stores the information entered by authorized church leaders, such as member directory details, attendance records, finance records (collections and expenses), tasks, follow-ups, programs, anniversaries, and related operational data."
        ),
        "2. Pastoral notes": "2. Pastoral notes",
        "Where enabled,": "Where enabled,",
        "pastoral prayer notes": "pastoral prayer notes",
        "may be stored in ChurchOps.": "may be stored in ChurchOps.",
        "These notes are restricted to the": "These notes are restricted to the",
        "Pastor only": "Pastor only",
        "through role-based access controls.": "through role-based access controls.",
        "3. Data sharing": "3. Data sharing",
        "We do": "We do",
        "not": "not",
        "sell, trade, or share church data with third parties for marketing or advertising.": (
            "sell, trade, or share church data with third parties for marketing or advertising."
        ),
        "4. Data hosting": "4. Data hosting",
        "ChurchOps uses a": "ChurchOps uses a",
        "secure cloud architecture": "secure cloud architecture",
        "Access is restricted and protected using modern security practices appropriate for internal church administration tools.": (
            "Access is restricted and protected using modern security practices appropriate for internal church administration tools."
        ),
        "5. Access control": "5. Access control",
        "Access to ChurchOps is controlled by the church through": "Access to ChurchOps is controlled by the church through",
        "role-based permissions": "role-based permissions",
        "Only authorized users can access approved areas. Sensitive information is restricted by role.": (
            "Only authorized users can access approved areas. Sensitive information is restricted by role."
        ),
        "6. Data export and deletion": "6. Data export and deletion",
        "A church may request a": "A church may request a",
        "data export": "data export",
        "and/or": "and/or",
        "deletion": "deletion",
        "of its data.": "of its data.",
        "Requests will be handled within a reasonable time, subject to identity verification and administrative confirmation.": (
            "Requests will be handled within a reasonable time, subject to identity verification and administrative confirmation."
        ),
        "7. Contact": "7. Contact",
        "For privacy questions or data requests, contact the ChurchOps team through your onboarding channel or the website contact form.": (
            "For privacy questions or data requests, contact the ChurchOps team through your onboarding channel or the website contact form."
        ),
        "Read Terms of Service": "Read Terms of Service",
        # --- Marketing terms.html ---
        "Terms of Service": "Terms of Service",
        "These terms explain how ChurchOps is provided and the responsibilities of each church using the platform.": (
            "These terms explain how ChurchOps is provided and the responsibilities of each church using the platform."
        ),
        "1. Church ownership of data": "1. Church ownership of data",
        "Each church owns": "Each church owns",
        "100% of its data": "100% of its data",
        "ChurchOps does not claim ownership of church records, content, or pastoral notes stored in the platform.": (
            "ChurchOps does not claim ownership of church records, content, or pastoral notes stored in the platform."
        ),
        "2. Account model": "2. Account model",
        "ChurchOps is a": "ChurchOps is a",
        "private, church-controlled system": "private, church-controlled system",
        "Each church operates in its own workspace with access restricted to authorized leaders.": (
            "Each church operates in its own workspace with access restricted to authorized leaders."
        ),
        "3. Acceptable use": "3. Acceptable use",
        "Users must use ChurchOps responsibly and only for church administration and pastoral support.": (
            "Users must use ChurchOps responsibly and only for church administration and pastoral support."
        ),
        "Churches are responsible for ensuring the accuracy of the information entered by their authorized users.": (
            "Churches are responsible for ensuring the accuracy of the information entered by their authorized users."
        ),
        "4. Pastoral judgment": "4. Pastoral judgment",
        "ChurchOps is provided": "ChurchOps is provided",
        "as-is": "as-is",
        "and is not a substitute for pastoral judgment, leadership decisions, or spiritual counsel. It is an administrative support tool.": (
            "and is not a substitute for pastoral judgment, leadership decisions, or spiritual counsel. It is an administrative support tool."
        ),
        "5. Service availability": "5. Service availability",
        "While we aim for reliable service, occasional downtime may occur due to maintenance, upgrades, or unforeseen issues.": (
            "While we aim for reliable service, occasional downtime may occur due to maintenance, upgrades, or unforeseen issues."
        ),
        "7. Changes": "7. Changes",
        "These terms may be updated to improve clarity, compliance, or product operations.": (
            "These terms may be updated to improve clarity, compliance, or product operations."
        ),
        "If changes are significant, we will make reasonable effort to notify the church administrators.": (
            "If changes are significant, we will make reasonable effort to notify the church administrators."
        ),
        "Read Privacy Policy": "Read Privacy Policy",

        # --- Marketing product.html ---
        "Who ChurchOps is for": "Who ChurchOps is for",
        "ChurchOps is a simple internal operating system that helps churches organize people, track activities, and support pastoral care — without the chaos of scattered spreadsheets and missed follow-ups.": (
            "ChurchOps is a simple internal operating system that helps churches organize people, track activities, and support pastoral care — without the chaos of scattered spreadsheets and missed follow-ups."
        ),
        "oversight, pastoral care support, and sensitive notes access.": (
            "oversight, pastoral care support, and sensitive notes access."
        ),
        "structured records, reporting, and streamlined operations.": (
            "structured records, reporting, and streamlined operations."
        ),
        "HODs / Ministers": "HODs / Ministers",
        "role-based access to their approved areas.": "role-based access to their approved areas.",
        "Core modules available today": "Core modules available today",
        "Directory": "Directory",
        "central member records and key contacts.": "central member records and key contacts.",
        "Attendance": "Attendance",
        "track services and participation.": "track services and participation.",
        "House Fellowship Attendance": "House Fellowship Attendance",
        "fellowship-level attendance tracking.": "fellowship-level attendance tracking.",
        "record and summarize giving.": "record and summarize giving.",
        "record spending and generate summaries.": "record spending and generate summaries.",
        "Tasks / Action Items": "Tasks / Action Items",
        "assign, track, and close operational work.": "assign, track, and close operational work.",
        "Programs": "Programs",
        "organize church programs and schedules.": "organize church programs and schedules.",
        "Follow-ups": "Follow-ups",
        "track engagement and member care workflows.": "track engagement and member care workflows.",
        "Anniversaries": "Anniversaries",
        "record and view key dates.": "record and view key dates.",
        "Privacy and access control": "Privacy and access control",
        "ChurchOps is built around": "ChurchOps is built around",
        "Sensitive information is only visible to authorized leaders.": (
            "Sensitive information is only visible to authorized leaders."
        ),
        "Pastoral prayer notes": "Pastoral prayer notes",
        "are restricted to the Pastor only.": "are restricted to the Pastor only.",
        "ChurchOps uses": "ChurchOps uses",
        "church-sized pricing": "church-sized pricing",
        "structured for real ministry budgets.": "structured for real ministry budgets.",
        "Pricing and onboarding are shared after a short demo based on your church size and needs.": (
            "Pricing and onboarding are shared after a short demo based on your church size and needs."
        ),
    },

    "fr": {
        # Global / UI
        "Language": "Langue",
        "English": "Anglais",
        "French": "Français",
        "Sign in": "Connexion",
        "Create account": "Créer un compte",
        "Username": "Nom d’utilisateur",
        "Password": "Mot de passe",
        "Show": "Afficher",
        "Hide": "Masquer",
        "Cancel": "Annuler",
        "Register a new account": "Créer un nouveau compte",

        # Marketing base.html
        "ChurchOps": "ChurchOps",
        "ChurchOps home": "Accueil ChurchOps",
        "Primary navigation": "Navigation principale",
        "Features": "Fonctionnalités",
        "Pricing": "Tarifs",
        "About": "À propos",
        "Early access": "Accès anticipé",
        "Go to dashboard": "Aller au tableau de bord",
        "Request early access": "Demander un accès anticipé",
        "A modern church operations platform built to bring clarity, structure, documentation, and reliable execution to ministry teams.": (
            "Une plateforme moderne de gestion d’église conçue pour apporter clarté, structure, documentation et exécution fiable aux équipes de ministère."
        ),
        "Built by": "Développé par",
        "Rubari Consulting Ltd.": "Rubari Consulting Ltd.",
        "Product": "Produit",
        "Documentation": "Documentation",
        "Company": "Entreprise",
        "Contact": "Contact",
        "Legal": "Mentions légales",
        "Privacy": "Confidentialité",
        "Terms": "Conditions",
        "All rights reserved.": "Tous droits réservés.",

        # Marketing home.html
        "ChurchOps — Church operations, organized": "ChurchOps — opérations d’église, organisées",
        "CHURCH OPERATIONS • ONE SYSTEM": "OPÉRATIONS D’ÉGLISE • UN SEUL SYSTÈME",
        "Church operations, finally organized.": "Les opérations de l’église, enfin organisées.",
        "ChurchOps is a simple internal operating system that helps churches organize people, track activities, and support pastoral care — without scattered spreadsheets, paper lists, or missed follow-ups.": (
            "ChurchOps est un système interne simple qui aide les églises à organiser les personnes, suivre les activités et soutenir le suivi pastoral — sans tableurs dispersés, listes papier ou relances manquées."
        ),
        "See what it includes": "Voir ce que ça inclut",
        "Currently onboarding churches in small batches. Secure. Role-based access. Built for multi-department teams.": (
            "Nous intégrons actuellement des églises par petits groupes. Sécurisé. Accès par rôles. Conçu pour des équipes multi-départements."
        ),
        "Best for:": "Idéal pour :",
        "Pastors, admin teams, HODs, ministers, and volunteers who need clarity and follow-through.": (
            "Pasteurs, équipes administratives, responsables de département, ministres et bénévoles qui ont besoin de clarté et de suivi."
        ),
        "ChurchOps dashboard preview": "Aperçu du tableau de bord ChurchOps",
        "ChurchOps dashboard showing people, tasks, finance, and reporting": (
            "Tableau de bord ChurchOps montrant les personnes, les tâches, les finances et les rapports"
        ),
        "Stop juggling tools.": "Arrêtez de jongler avec les outils.",
        "Replace scattered spreadsheets, chats, and paper lists with one shared system your team can trust.": (
            "Remplacez les tableurs dispersés, les discussions et les listes papier par un système unique et partagé en lequel votre équipe peut avoir confiance."
        ),
        "Stay aligned as a team.": "Restez alignés en équipe.",
        "Clear owners, clear status, clear next steps — so nothing gets lost between departments.": (
            "Des responsables clairs, un statut clair, des prochaines étapes claires — pour que rien ne se perde entre les départements."
        ),
        "Get visibility, fast.": "Gagnez en visibilité, rapidement.",
        "See what’s happening this week across the church — and what still needs attention.": (
            "Voyez ce qui se passe cette semaine dans l’église — et ce qui nécessite encore une attention."
        ),
        "Built for real church leadership teams": "Conçu pour de vraies équipes de leadership",
        "Designed around how churches actually run week to week — with clear roles and clear access.": (
            "Conçu selon la manière dont les églises fonctionnent réellement, semaine après semaine — avec des rôles et des accès clairs."
        ),
        "Pastors": "Pasteurs",
        "Leadership oversight and pastoral care visibility, without chasing updates.": (
            "Supervision du leadership et visibilité du suivi pastoral, sans courir après les mises à jour."
        ),
        "Church Admin": "Administration",
        "Structured records, attendance tracking, and reporting that reduces admin stress.": (
            "Des dossiers structurés, le suivi des présences et des rapports qui réduisent le stress administratif."
        ),
        "HODs & Ministry Leaders": "Chefs de département & leaders de ministère",
        "Role-based access to approved areas only — so leaders can execute without confusion.": (
            "Accès par rôles uniquement aux zones approuvées — pour que les leaders exécutent sans confusion."
        ),
        "What ChurchOps helps you do": "Ce que ChurchOps vous aide à faire",
        "Outcomes that bring calm, clarity, and follow-through across your church.": (
            "Des résultats qui apportent calme, clarté et suivi dans toute l’église."
        ),
        "Keep an accurate directory": "Maintenir un répertoire à jour",
        "Know who is in your church — organized, searchable, and easy to maintain.": (
            "Sachez qui est dans votre église — organisé, recherchable et facile à maintenir."
        ),
        "Track attendance without manual collation": "Suivre les présences sans compilation manuelle",
        "Capture attendance consistently and reduce spreadsheet fatigue.": (
            "Collectez les présences de façon cohérente et réduisez la fatigue des tableurs."
        ),
        "Support pastoral care with follow-through": "Soutenir le suivi pastoral",
        "Reduce missed follow-ups by keeping operations, tasks, and people in one place.": (
            "Réduisez les relances manquées en gardant les opérations, les tâches et les personnes au même endroit."
        ),
        "What’s included (MVP)": "Ce qui est inclus (MVP)",
        "A working foundation you can build on — shaped by real church workflows.": (
            "Une base fonctionnelle sur laquelle vous pouvez construire — façonnée par de vrais processus d’église."
        ),
        "People": "Personnes",
        "People Directory": "Répertoire des membres",
        "Members, departments, contacts — organized, searchable, and easy to maintain.": (
            "Membres, départements, contacts — organisés, recherchables et faciles à maintenir."
        ),
        "Insights": "Analyses",
        "Attendance & Reporting": "Présences & rapports",
        "Track services and groups, spot trends, and reduce spreadsheet fatigue.": (
            "Suivez les services et groupes, repérez les tendances et réduisez la fatigue des tableurs."
        ),
        "Execution": "Exécution",
        "Tasks & Action Items": "Tâches & actions",
        "Assign work, track progress, and close loops with simple accountability.": (
            "Attribuez le travail, suivez l’avancement et bouclez avec une responsabilité simple."
        ),
        "Planning": "Planification",
        "Events & Calendar": "Événements & calendrier",
        "Plan services and activities with clarity the whole team can follow.": (
            "Planifiez les services et activités avec une clarté que toute l’équipe peut suivre."
        ),
        "Stewardship": "Bonne gestion",
        "Finance Tracking": "Suivi des finances",
        "Offerings, expenses, and reporting designed for transparency and trust.": (
            "Offrandes, dépenses et rapports conçus pour la transparence et la confiance."
        ),
        "Docs": "Docs",
        "Store policies, SOPs, runbooks, and internal knowledge — with role-based and department restrictions.": (
            "Stockez les politiques, procédures, guides et connaissances internes — avec des restrictions par rôles et par département."
        ),
        "How it works": "Comment ça marche",
        "Simple setup. Clear roles. Reliable execution every week.": (
            "Mise en place simple. Rôles clairs. Exécution fiable chaque semaine."
        ),
        "Set up your structure": "Mettez en place votre structure",
        "Create departments, roles, and access aligned to how your church already functions.": (
            "Créez des départements, des rôles et des accès alignés sur le fonctionnement de votre église."
        ),
        "Invite your team": "Invitez votre équipe",
        "Admins, pastors, HODs, ministers — everyone sees what they need, nothing more.": (
            "Admins, pasteurs, responsables de département, ministres — chacun voit ce dont il a besoin, rien de plus."
        ),
        "Run weekly operations": "Gérez les opérations hebdomadaires",
        "Attendance, tasks, events, and reporting in one consistent workflow.": (
            "Présences, tâches, événements et rapports dans un seul flux de travail cohérent."
        ),
        "Why ChurchOps exists": "Pourquoi ChurchOps existe",
        "Because churches deserve tools that respect their structure, values, and pace.": (
            "Parce que les églises méritent des outils qui respectent leur structure, leurs valeurs et leur rythme."
        ),
        "Role-based access": "Accès par rôles",
        "Protect sensitive information while giving each leader the tools they need.": (
            "Protégez les informations sensibles tout en donnant à chaque leader les outils nécessaires."
        ),
        "Department-ready": "Prêt pour les départements",
        "Works across units — media, choir, ushering, welfare, children’s church, and more.": (
            "Fonctionne pour tous les services — médias, chorale, accueil, action sociale, école du dimanche, et plus encore."
        ),
        "Built for calm execution": "Conçu pour une exécution sereine",
        "Less chasing people. More follow-through. More peace of mind.": (
            "Moins de course après les gens. Plus de suivi. Plus de tranquillité d’esprit."
        ),
        "Get early access to ChurchOps": "Obtenez un accès anticipé à ChurchOps",
        "We’ll walk you through setup and answer your questions. No pressure — just clarity.": (
            "Nous vous accompagnons pour la mise en place et répondons à vos questions. Sans pression — juste de la clarté."
        ),
        "Onboarding churches in small batches.": "Intégration des églises par petits groupes.",

        # Marketing features.html
        "Your church’s operating hub that's built for ministry teams.": (
            "Le centre opérationnel de votre église, conçu pour les équipes de ministère."
        ),
        "ChurchOps brings your people, planning, stewardship, volunteers, documentation, and reporting into one reliable system so leaders lead, teams execute, and nothing falls through the cracks.": (
            "ChurchOps réunit vos membres, la planification, la bonne gestion, les bénévoles, la documentation et les rapports dans un seul système fiable — pour que les leaders dirigent, les équipes exécutent et que rien ne passe à travers les mailles du filet."
        ),
        "Request a demo": "Demander une démo",
        "Talk to us": "Parlez-nous",
        "Secure. Role-based access. Designed for multi-department teams.": (
            "Sécurisé. Accès par rôles. Conçu pour des équipes multi-départements."
        ),
        "Everything your church needs in one system": "Tout ce dont votre église a besoin, dans un seul système",
        "Operations, stewardship, people, and reporting that's designed to work together.": (
            "Opérations, bonne gestion, membres et rapports — pensés pour fonctionner ensemble."
        ),
        "Volunteer & Team Oversight": "Gestion des bénévoles et des équipes",
        "Know who is serving where, what’s pending, and what needs follow-up.": (
            "Sachez qui sert où, ce qui est en attente et ce qui nécessite un suivi."
        ),
        "Dashboards & Reporting": "Tableaux de bord & rapports",
        "Visibility across departments without chasing people for updates.": (
            "Visibilité entre les départements sans courir après les mises à jour."
        ),
        "Collections": "Collectes",
        "Track offerings in a consistent format built for transparency.": (
            "Suivez les offrandes dans un format cohérent, conçu pour la transparence."
        ),
        "Expenses": "Dépenses",
        "Record expenses and keep the operational picture complete.": (
            "Enregistrez les dépenses et gardez une vue complète des opérations."
        ),
        "Policies, SOPs, and runbooks in one place — with department-based visibility when needed.": (
            "Politiques, procédures et guides au même endroit — avec une visibilité par département si nécessaire."
        ),
        "Assign work, track progress, and close loops with clear accountability.": (
            "Attribuez le travail, suivez l’avancement et bouclez avec une responsabilité claire."
        ),
        "Programs → Action Items → Tasks": "Programmes → Actions → Tâches",
        "Break church operations into structured work: goals, actionable cards, and trackable tasks.": (
            "Décomposez les opérations de l’église en travail structuré : objectifs, actions et tâches traçables."
        ),
        "Clear owners & departments": "Responsables et départements clairs",
        "Know who is responsible, what team owns it, and what’s blocking progress.": (
            "Sachez qui est responsable, quelle équipe en est propriétaire et ce qui bloque l’avancement."
        ),
        "Simple boards that move": "Des tableaux simples qui avancent",
        "Drag-and-drop status updates help teams keep work flowing without messy spreadsheets.": (
            "Les mises à jour par glisser-déposer aident les équipes à faire avancer le travail sans tableurs désordonnés."
        ),
        "Plan the year, organize the week, and keep every department aligned.": (
            "Planifiez l’année, organisez la semaine et gardez chaque département aligné."
        ),
        "Programs that match your calendar": "Des programmes adaptés à votre calendrier",
        "Build annual or quarterly programs and keep the church aligned around them.": (
            "Créez des programmes annuels ou trimestriels et alignez l’église autour d’eux."
        ),
        "Repeatable weekly rhythm": "Un rythme hebdomadaire reproductible",
        "Standardize recurring operations so nothing gets reinvented every week.": (
            "Standardisez les opérations récurrentes pour que rien ne soit réinventé chaque semaine."
        ),
        "One plan everyone can follow": "Un seul plan que tout le monde peut suivre",
        "Pastors, admins, HODs, ministers — each role sees what matters to them.": (
            "Pasteurs, admins, responsables de département, ministres — chaque rôle voit ce qui compte pour lui."
        ),
        "Visibility": "Visibilité",
        "Know what’s happening across people, work, and stewardship all in one view.": (
            "Voyez ce qui se passe côté membres, travail et bonne gestion — dans une seule vue."
        ),
        "Dashboards that tell the truth": "Des tableaux de bord qui reflètent la réalité",
        "See what’s active, blocked, and done without chasing updates.": (
            "Voyez ce qui est actif, bloqué et terminé sans courir après les mises à jour."
        ),
        "Stewardship with clarity": "Bonne gestion avec clarté",
        "Collections + expenses in one place for transparent reporting.": (
            "Collectes + dépenses au même endroit pour des rapports transparents."
        ),
        "Cleaner handoffs": "Des passations plus propres",
        "Everyone knows what’s next and who owns it.": (
            "Tout le monde sait quelle est la prochaine étape et qui en est responsable."
        ),
        "Want to see ChurchOps in action?": "Vous voulez voir ChurchOps en action ?",
        "We’ll tailor the walkthrough to your church structure and priorities.": (
            "Nous adapterons la présentation à la structure et aux priorités de votre église."
        ),
        "No pressure. Just clarity.": "Sans pression. Juste de la clarté.",

        # Marketing about.html
        "Built for real church operations.": "Conçu pour les vraies opérations d’église.",
        "ChurchOps helps church teams run weekly ministry work with clarity, structure, and accountability without the chaos of scattered spreadsheets, chats, and disconnected tools.": (
            "ChurchOps aide les équipes d’église à gérer le travail hebdomadaire du ministère avec clarté, structure et responsabilité — sans le chaos des tableurs dispersés, des discussions et des outils déconnectés."
        ),
        "Explore features": "Explorer les fonctionnalités",
        "One home for operations": "Un seul endroit pour les opérations",
        "People, tasks, programs, schedules, and reporting.": (
            "Membres, tâches, programmes, plannings et rapports."
        ),
        "Built for teams": "Conçu pour les équipes",
        "Role-based access for pastors, admins, HODs, and ministers.": (
            "Accès par rôles pour les pasteurs, admins, responsables de département et ministres."
        ),
        "Designed for the weekly rhythm": "Pensé pour le rythme hebdomadaire",
        "Plan, execute, track, and follow through every week.": (
            "Planifiez, exécutez, suivez et assurez le suivi chaque semaine."
        ),
        "What you get": "Ce que vous obtenez",
        "Clarity:": "Clarté :",
        "who is doing what, by when.": "qui fait quoi, et pour quand.",
        "Accountability:": "Responsabilité :",
        "action items and task rollups that reflect reality.": (
            "des actions et des synthèses de tâches qui reflètent la réalité."
        ),
        "Consistency:": "Cohérence :",
        "repeatable weekly workflows for teams.": (
            "des flux de travail hebdomadaires reproductibles pour les équipes."
        ),
        "Visibility:": "Visibilité :",
        "leaders see what’s happening across departments.": (
            "les leaders voient ce qui se passe dans tous les départements."
        ),
        "Principles we build with": "Nos principes de conception",
        "Practical, secure, and designed for real-world church teams.": (
            "Pratique, sécurisé et conçu pour des équipes d’église réelles."
        ),
        "Practical": "Pratique",
        "Simple by default": "Simple par défaut",
        "Fast to learn, easy to use, and built around real church workflows.": (
            "Rapide à apprendre, facile à utiliser et construit autour de vrais processus d’église."
        ),
        "Secure": "Sécurisé",
        "People see what they need and nothing they shouldn’t.": (
            "Chacun voit ce dont il a besoin, et rien de plus."
        ),
        "Reliable": "Fiable",
        "Designed to execute": "Conçu pour exécuter",
        "Tasks, follow-through, and rollups that support accountability.": (
            "Des tâches, du suivi et des synthèses qui soutiennent la responsabilité."
        ),
        "Want to see it in action?": "Vous voulez le voir en action ?",
        "Tell us what you’re trying to manage and we’ll walk you through a demo.": (
            "Dites-nous ce que vous cherchez à gérer et nous vous ferons une démo."
        ),

        # Marketing contact.html
        "Request Early Access": "Demander un accès anticipé",
        "We’re onboarding churches in small batches. Share a few details and we’ll follow up with next steps within 24–48 hours.": (
            "Nous intégrons des églises par petits groupes. Partagez quelques informations et nous vous recontacterons avec les prochaines étapes sous 24–48 heures."
        ),
        "What you can expect": "À quoi vous attendre",
        "Guided setup": "Mise en place accompagnée",
        "We’ll help you structure departments, roles, and access to match how your church operates.": (
            "Nous vous aiderons à structurer les départements, les rôles et les accès pour correspondre au fonctionnement de votre église."
        ),
        "Feedback-driven improvement": "Amélioration guidée par vos retours",
        "Your input helps shape the next modules and refinements.": (
            "Vos retours aident à façonner les prochains modules et améliorations."
        ),
        "Prefer email? Contact": "Vous préférez un email ? Contactez",
        "and we’ll follow up.": "et nous vous répondrons.",
        "✅ Thanks! Your request has been received. We’ll reach out within 24–48 hours.": (
            "✅ Merci ! Votre demande a été reçue. Nous vous contacterons sous 24–48 heures."
        ),
        "Book a 20-min walkthrough": "Réserver une présentation de 20 min",
        "Back to ChurchOps website": "Retour au site ChurchOps",
        "Tell us about your church": "Parlez-nous de votre église",
        "Share a few details so we can onboard you smoothly.": (
            "Partagez quelques informations pour que l’intégration se passe au mieux."
        ),
        "Church Name *": "Nom de l’église *",
        "Church name": "Nom de l’église",
        "Your Name *": "Votre nom *",
        "Your name": "Votre nom",
        "Your Role *": "Votre rôle *",
        "Select a role": "Sélectionnez un rôle",
        "Pastor": "Pasteur",
        "Administrator": "Administrateur",
        "Ministry Leader": "Leader de ministère",
        "Head of Department": "Chef de département",
        "Other": "Autre",
        "Email *": "Email *",
        "Phone (optional)": "Téléphone (optionnel)",
        "Approximate Church Size (optional)": "Taille approximative de l’église (optionnel)",
        "What would you like ChurchOps to help with? (optional)": (
            "Sur quoi souhaitez-vous que ChurchOps vous aide ? (optionnel)"
        ),
        "Attendance tracking, people directory, tasks, events, announcements, finance…": (
            "Suivi des présences, répertoire des membres, tâches, événements, annonces, finances…"
        ),
        "No obligation. No pressure. Just a conversation.": (
            "Aucune obligation. Aucune pression. Juste une conversation."
        ),

        # Marketing pricing.html (NEW)
        "Pricing": "Tarifs",
        "Simple pricing that scales with your church": "Une tarification simple qui s’adapte à votre église",
        "Start with what you need today. Upgrade when your team grows.": (
            "Commencez avec ce dont vous avez besoin aujourd’hui. Passez au niveau supérieur lorsque votre équipe grandit."
        ),
        "View features": "Voir les fonctionnalités",

        "Starter": "Démarrage",
        "For small teams getting organized": "Pour les petites équipes qui s’organisent",
        "Most churches start here": "La plupart des églises commencent ici",
        "Free": "Gratuit",
        "to evaluate": "pour évaluer",
        "People directory": "Répertoire des membres",
        "Basic attendance tracking": "Suivi de présence de base",
        "Tasks & action items": "Tâches & actions",
        "We’ll help you set it up the right way.": "Nous vous aiderons à le configurer correctement.",

        "Growth": "Croissance",
        "For multi-department execution": "Pour l’exécution multi-départements",
        "Recommended": "Recommandé",
        "Custom": "Sur mesure",
        "based on size": "selon la taille",
        "Everything in Starter": "Tout ce qui est inclus dans Démarrage",
        "Department workflows": "Flux de travail par département",
        "Dashboards & reporting": "Tableaux de bord & rapports",
        "Priority support": "Support prioritaire",
        "We’ll recommend the right plan for your team.": "Nous vous recommanderons le bon plan pour votre équipe.",

        "Enterprise": "Entreprise",
        "For large churches with governance needs": "Pour les grandes églises avec des besoins de gouvernance",
        "Advanced controls": "Contrôles avancés",
        "engagement": "accompagnement",
        "Everything in Growth": "Tout ce qui est inclus dans Croissance",
        "Advanced permissions & audit": "Autorisations avancées & audit",
        "Dedicated onboarding": "Intégration dédiée",
        "Custom integrations": "Intégrations sur mesure",
        "Request a quote": "Demander un devis",
        "Designed for accountability and scale.": "Conçu pour la responsabilité et la montée en charge.",

        "Clear roles & access": "Rôles et accès clairs",
        "Fast onboarding": "Intégration rapide",
        "No chaos, just clarity": "Plus de chaos, juste de la clarté",
        "We guide setup so your workflows work from day one.": (
            "Nous accompagnons la mise en place pour que vos processus fonctionnent dès le premier jour."
        ),
        "Run the week with confidence — tasks, attendance, events, and reporting.": (
            "Gérez la semaine en toute confiance — tâches, présences, événements et rapports."
        ),

        "FAQ": "FAQ",
        "The common questions churches ask before getting started.": (
            "Les questions les plus fréquentes avant de commencer."
        ),
        "Do you offer onboarding help?": "Proposez-vous de l’aide à l’intégration ?",
        "Yes — we’ll help you set up roles, departments, and workflows so ChurchOps fits your real operations.": (
            "Oui — nous vous aidons à configurer les rôles, les départements et les processus afin que ChurchOps corresponde à vos opérations réelles."
        ),
        "Can we start small and expand later?": "Peut-on commencer petit et évoluer plus tard ?",
        "Absolutely. Start with core features, then add departments, reporting, and advanced controls as you grow.": (
            "Absolument. Commencez avec les fonctionnalités de base, puis ajoutez des départements, des rapports et des contrôles avancés à mesure que vous grandissez."
        ),
        "Is ChurchOps secure?": "ChurchOps est-il sécurisé ?",
        "ChurchOps is built around role-based access and controlled visibility, so sensitive information stays protected.": (
            "ChurchOps est conçu autour d’un accès par rôles et d’une visibilité contrôlée, afin que les informations sensibles restent protégées."
        ),
        "How do we get a quote?": "Comment obtenir un devis ?",
        "Use the demo request form and tell us your church size and what you want to manage — we’ll respond quickly.": (
            "Utilisez le formulaire de demande de démo et indiquez la taille de votre église et ce que vous souhaitez gérer — nous répondrons rapidement."
        ),
        "Want a plan that fits your church?": "Vous voulez un plan adapté à votre église ?",
        "We’ll recommend the simplest setup that solves your real weekly needs.": (
            "Nous recommanderons la configuration la plus simple qui répond à vos besoins hebdomadaires réels."
        ),
        # --- Marketing company.html ---
        "Product ownership": "Propriété du produit",
        "is a product of": "est un produit de",
        "About Rubari Consulting": "À propos de Rubari Consulting",
        "ChurchOps is a product built to help churches run smoothly, protect sensitive information, and support pastoral care.": (
            "ChurchOps est un produit conçu pour aider les églises à fonctionner harmonieusement, protéger les informations sensibles et soutenir le suivi pastoral."
        ),
        "Rubari Consulting builds practical digital tools that help organizations operate better — with strong focus on usability, security, automation, and real-world adoption.": (
            "Rubari Consulting crée des outils numériques pratiques qui aident les organisations à mieux fonctionner — avec un fort accent sur la convivialité, la sécurité, l’automatisation et l’adoption dans le monde réel."
        ),
        "Website:": "Site web :",
        "Founder:": "Fondateur :",
        "Based in:": "Basé au :",
        "Visit Rubari Consulting": "Visiter Rubari Consulting",

        # --- Marketing privacy.html ---
        "Privacy Policy": "Politique de confidentialité",
        "ChurchOps is designed to protect sensitive church information. This policy explains what we collect, how we use it, and how we keep it secure.": (
            "ChurchOps est conçu pour protéger les informations sensibles de l’église. Cette politique explique ce que nous collectons, comment nous l’utilisons et comment nous le sécurisons."
        ),
        "1. What ChurchOps stores": "1. Ce que ChurchOps stocke",
        "ChurchOps stores the information entered by authorized church leaders, such as member directory details, attendance records, finance records (collections and expenses), tasks, follow-ups, programs, anniversaries, and related operational data.": (
            "ChurchOps stocke les informations saisies par les responsables autorisés de l’église, telles que les détails du répertoire des membres, les registres de présence, les données financières (collectes et dépenses), les tâches, les suivis, les programmes, les anniversaires et les données opérationnelles associées."
        ),
        "2. Pastoral notes": "2. Notes pastorales",
        "Where enabled,": "Lorsque cette option est activée,",
        "pastoral prayer notes": "notes de prière pastorales",
        "may be stored in ChurchOps.": "peuvent être stockées dans ChurchOps.",
        "These notes are restricted to the": "Ces notes sont limitées au",
        "Pastor only": "Pasteur uniquement",
        "through role-based access controls.": "grâce aux contrôles d’accès basés sur les rôles.",
        "3. Data sharing": "3. Partage des données",
        "We do": "Nous ne",
        "not": "pas",
        "sell, trade, or share church data with third parties for marketing or advertising.": (
            "vendons, échangeons ou partageons les données de l’église avec des tiers à des fins de marketing ou de publicité."
        ),
        "4. Data hosting": "4. Hébergement des données",
        "ChurchOps uses a": "ChurchOps utilise une",
        "secure cloud architecture": "architecture cloud sécurisée",
        "Access is restricted and protected using modern security practices appropriate for internal church administration tools.": (
            "L’accès est restreint et protégé à l’aide de pratiques de sécurité modernes adaptées aux outils internes d’administration d’église."
        ),
        "5. Access control": "5. Contrôle d’accès",
        "Access to ChurchOps is controlled by the church through": "L’accès à ChurchOps est contrôlé par l’église via des",
        "role-based permissions": "autorisations basées sur les rôles",
        "Only authorized users can access approved areas. Sensitive information is restricted by role.": (
            "Seuls les utilisateurs autorisés peuvent accéder aux zones approuvées. Les informations sensibles sont limitées selon le rôle."
        ),
        "6. Data export and deletion": "6. Exportation et suppression des données",
        "A church may request a": "Une église peut demander une",
        "data export": "exportation des données",
        "and/or": "et/ou la",
        "deletion": "suppression",
        "of its data.": "de ses données.",
        "Requests will be handled within a reasonable time, subject to identity verification and administrative confirmation.": (
            "Les demandes seront traitées dans un délai raisonnable, sous réserve de vérification d’identité et de confirmation administrative."
        ),
        "7. Contact": "7. Contact",
        "For privacy questions or data requests, contact the ChurchOps team through your onboarding channel or the website contact form.": (
            "Pour toute question de confidentialité ou demande liée aux données, contactez l’équipe ChurchOps via votre canal d’intégration ou le formulaire de contact du site."
        ),
        "Read Terms of Service": "Lire les conditions d’utilisation",
        # --- Marketing terms.html ---
        "Terms of Service": "Conditions d’utilisation",
        "These terms explain how ChurchOps is provided and the responsibilities of each church using the platform.": (
            "Ces conditions expliquent comment ChurchOps est fourni et les responsabilités de chaque église qui utilise la plateforme."
        ),
        "1. Church ownership of data": "1. Propriété des données par l’église",
        "Each church owns": "Chaque église possède",
        "100% of its data": "100 % de ses données",
        "ChurchOps does not claim ownership of church records, content, or pastoral notes stored in the platform.": (
            "ChurchOps ne revendique aucune propriété sur les registres de l’église, le contenu ou les notes pastorales stockés sur la plateforme."
        ),
        "2. Account model": "2. Modèle de compte",
        "ChurchOps is a": "ChurchOps est un",
        "private, church-controlled system": "système privé contrôlé par l’église",
        "Each church operates in its own workspace with access restricted to authorized leaders.": (
            "Chaque église fonctionne dans son propre espace de travail, avec un accès limité aux responsables autorisés."
        ),
        "3. Acceptable use": "3. Utilisation acceptable",
        "Users must use ChurchOps responsibly and only for church administration and pastoral support.": (
            "Les utilisateurs doivent utiliser ChurchOps de manière responsable et uniquement pour l’administration de l’église et le soutien pastoral."
        ),
        "Churches are responsible for ensuring the accuracy of the information entered by their authorized users.": (
            "Les églises sont responsables de l’exactitude des informations saisies par leurs utilisateurs autorisés."
        ),
        "4. Pastoral judgment": "4. Jugement pastoral",
        "ChurchOps is provided": "ChurchOps est fourni",
        "as-is": "tel quel",
        "and is not a substitute for pastoral judgment, leadership decisions, or spiritual counsel. It is an administrative support tool.": (
            "et ne remplace pas le jugement pastoral, les décisions de leadership ou le conseil spirituel. Il s’agit d’un outil de support administratif."
        ),
        "5. Service availability": "5. Disponibilité du service",
        "While we aim for reliable service, occasional downtime may occur due to maintenance, upgrades, or unforeseen issues.": (
            "Bien que nous visons un service fiable, des interruptions occasionnelles peuvent survenir en raison de la maintenance, des mises à niveau ou d’imprévus."
        ),
        "7. Changes": "7. Modifications",
        "These terms may be updated to improve clarity, compliance, or product operations.": (
            "Ces conditions peuvent être mises à jour pour améliorer la clarté, la conformité ou le fonctionnement du produit."
        ),
        "If changes are significant, we will make reasonable effort to notify the church administrators.": (
            "Si les changements sont importants, nous ferons un effort raisonnable pour en informer les administrateurs de l’église."
        ),
        "Read Privacy Policy": "Lire la politique de confidentialité",
        # --- Marketing product.html ---
        "Who ChurchOps is for": "À qui s’adresse ChurchOps",
        "ChurchOps is a simple internal operating system that helps churches organize people, track activities, and support pastoral care — without the chaos of scattered spreadsheets and missed follow-ups.": (
            "ChurchOps est un système interne simple qui aide les églises à organiser les membres, suivre les activités et soutenir le suivi pastoral — sans le chaos des tableurs dispersés et des relances manquées."
        ),
        "oversight, pastoral care support, and sensitive notes access.": (
            "supervision, soutien au suivi pastoral et accès aux notes sensibles."
        ),
        "structured records, reporting, and streamlined operations.": (
            "dossiers structurés, rapports et opérations simplifiées."
        ),
        "HODs / Ministers": "Chefs de département / Ministres",
        "role-based access to their approved areas.": (
            "accès par rôles à leurs zones approuvées."
        ),
        "Core modules available today": "Modules disponibles aujourd’hui",
        "Directory": "Répertoire",
        "central member records and key contacts.": (
            "dossiers des membres et contacts clés au même endroit."
        ),
        "Attendance": "Présences",
        "track services and participation.": "suivi des services et de la participation.",
        "House Fellowship Attendance": "Présences en cellule / maison",
        "fellowship-level attendance tracking.": (
            "suivi des présences au niveau des cellules."
        ),
        "record and summarize giving.": "enregistrer et résumer les dons.",
        "record spending and generate summaries.": (
            "enregistrer les dépenses et générer des synthèses."
        ),
        "Tasks / Action Items": "Tâches / Actions",
        "assign, track, and close operational work.": (
            "attribuer, suivre et clôturer le travail opérationnel."
        ),
        "Programs": "Programmes",
        "organize church programs and schedules.": (
            "organiser les programmes et plannings de l’église."
        ),
        "Follow-ups": "Suivi",
        "track engagement and member care workflows.": (
            "suivre l’engagement et les flux de suivi des membres."
        ),
        "Anniversaries": "Anniversaires",
        "record and view key dates.": "enregistrer et voir les dates clés.",
        "Privacy and access control": "Confidentialité et contrôle d’accès",
        "ChurchOps is built around": "ChurchOps est construit autour de",
        "Sensitive information is only visible to authorized leaders.": (
            "Les informations sensibles ne sont visibles que par les responsables autorisés."
        ),
        "Pastoral prayer notes": "Notes pastorales de prière",
        "are restricted to the Pastor only.": (
            "sont réservées uniquement au Pasteur."
        ),
        "ChurchOps uses": "ChurchOps utilise une",
        "church-sized pricing": "tarification adaptée à la taille de l’église",
        "structured for real ministry budgets.": (
            "conçue pour de vrais budgets de ministère."
        ),
        "Pricing and onboarding are shared after a short demo based on your church size and needs.": (
            "La tarification et l’intégration sont partagées après une courte démo, selon la taille et les besoins de votre église."
        ),

        # Add these to your FR translations map in i18n.py

        "Collections": "Collectes",
        "Enter collection": "Saisir une collecte",
        "Offerings, tithes and other income recorded through ChurchOps.": "Offrandes, dîmes et autres revenus enregistrés dans ChurchOps.",
        "Tenant": "Locataire",
        "Total collections (all time)": "Total des collectes (tout le temps)",
        "All recorded income": "Tous les revenus enregistrés",
        "This month": "Ce mois-ci",
        "Based on collection dates": "Selon les dates de collecte",
        "Average per record": "Moyenne par enregistrement",
        "{n} record(s) total": "{n} enregistrement(s) au total",
        "Last month total": "Total du mois dernier",
        "Entries this month": "Entrées ce mois-ci",
        "for quick month-to-month comparison": "pour une comparaison rapide mois à mois",

        "Bulk import (CSV)": "Importation en masse (CSV)",
        "Export CSV": "Exporter CSV",
        "Refresh": "Actualiser",

        "Totals by Service Type": "Totaux par type de service",
        "Service type": "Type de service",
        "Total amount": "Montant total",

        "Totals by Payment Method": "Totaux par mode de paiement",
        "Payment method": "Mode de paiement",

        "Entries": "Entrées",
        "Date": "Date",
        "Category": "Catégorie",
        "Amount": "Montant",
        "Note": "Note",

        "Record a single collection for a service.": "Enregistrer une collecte unique pour un service.",
        "e.g. Sunday Service": "ex. Service du dimanche",
        "e.g. Tithes, Offering": "ex. Dîmes, Offrande",
        "Note (optional)": "Note (facultatif)",
        "Save": "Enregistrer",
        "Cancel": "Annuler",

        "Bulk import – Collections": "Importation en masse – Collectes",
        "Upload a CSV file to append multiple collection records at once.": "Téléversez un fichier CSV pour ajouter plusieurs collectes en une seule fois.",
        "Expected columns (header row, not case-sensitive)": "Colonnes attendues (ligne d’en-tête, insensible à la casse)",
        "Service Type": "Type de service",
        "CSV file": "Fichier CSV",
        "Upload & import": "Téléverser et importer",
        "Back to collections": "Retour aux collectes",

        "Please choose a CSV file to upload.": "Veuillez choisir un fichier CSV à téléverser.",
        "Imported {n} record(s) successfully.": "{n} enregistrement(s) importé(s) avec succès.",
        "No collections recorded yet.": "Aucune collecte enregistrée pour le moment.",
        "Unspecified": "Non précisé",
        "Import collections (CSV)": "Importer des collectes (CSV)",

        # i18n.py (add to your FR translations dict)

        
        "Expenses": "Dépenses",
        "Enter Expense": "Saisir une dépense",
        "Recorded expenses for the church.": "Dépenses enregistrées pour l’église.",

        "Total expenses (all time)": "Total des dépenses (depuis le début)",
        "All recorded expenses": "Toutes les dépenses enregistrées",

        "This month": "Ce mois-ci",
        "Based on expense dates": "Basé sur les dates de dépense",

        "Average per record": "Moyenne par enregistrement",
        "record(s) total": "enregistrement(s) au total",

        "Last month total": "Total du mois dernier",
        "Entries this month": "Entrées ce mois-ci",

        "Bulk import (CSV)": "Importation en lot (CSV)",
        "Export CSV": "Exporter CSV",
        "Refresh": "Actualiser",

        "Entries": "Entrées",
        "Date": "Date",
        "Category": "Catégorie",
        "Amount": "Montant",
        "Note": "Note",

        "No expenses recorded yet.": "Aucune dépense enregistrée pour le moment.",

        "Record a new church expense.": "Enregistrer une nouvelle dépense de l’église.",
        "Rent, utilities, supplies...": "Loyer, services publics, fournitures…",
        "Amount (CAD)": "Montant (CAD)",
        "Note (optional)": "Note (optionnelle)",
        "Save expense": "Enregistrer la dépense",
        "Cancel": "Annuler",

        "Bulk Import Expenses": "Importation en lot — Dépenses",
        "Upload a CSV file with columns like:": "Téléversez un fichier CSV avec des colonnes comme :",
        "date, category, amount, note": "date, catégorie, montant, note",
        "CSV file": "Fichier CSV",
        "Import": "Importer",

        "Tenant": "Locataire",
        
       
    },
}

SUPPORTED = ("en", "fr")


def _norm_lang(lang: str) -> str:
    """
    Normalize lang codes:
      - 'fr-CA' / 'fr_CA' -> 'fr'
      - 'en-US' -> 'en'
      - unknown -> 'en'
    """
    v = (lang or "").strip().lower()
    if not v:
        return "en"
    v = v.replace("_", "-")
    base = v.split("-")[0].strip()
    return base if base in SUPPORTED else "en"


def _key_variants(key: str) -> list[str]:
    """
    Generate a few safe fallback variants for common punctuation differences.
    This helps when templates contain curly quotes or different dash characters.
    """
    if key is None:
        return [""]

    k = str(key)

    # normalize whitespace
    k_ws = " ".join(k.replace("\u00a0", " ").split())

    # common punctuation swaps
    replacements = {
        "\u2019": "'",   # right single quote -> apostrophe
        "\u2018": "'",   # left single quote  -> apostrophe
        "\u201c": '"',   # left double quote  -> "
        "\u201d": '"',   # right double quote -> "
        "\u2014": "-",   # em dash -> hyphen
        "\u2013": "-",   # en dash -> hyphen
        "\u2212": "-",   # minus -> hyphen
        "\u2026": "...", # ellipsis -> three dots
    }

    def _swap(s: str) -> str:
        out = s
        for a, b in replacements.items():
            out = out.replace(a, b)
        return out

    k_ascii = _swap(k_ws)

    # Also try a "smart punctuation" version (reverse of apostrophe only),
    # useful if translations are stored with curly apostrophes but template uses straight.
    k_smart = k_ws.replace("'", "\u2019")

    # Deduplicate while preserving order
    seen: set[str] = set()
    out_list: list[str] = []
    for v in (k, k_ws, k_ascii, k_smart):
        if v not in seen:
            seen.add(v)
            out_list.append(v)

    return out_list


def t(key: str, lang: str) -> str:
    lang_n = _norm_lang(lang)

    # Fast path
    table = TRANSLATIONS.get(lang_n, {})
    if key in table:
        return table[key]

    # Try variants
    for k in _key_variants(key):
        if k in table:
            return table[k]

    # Fall back to English table (including variants)
    en_table = TRANSLATIONS.get("en", {})
    if key in en_table:
        return en_table[key]
    for k in _key_variants(key):
        if k in en_table:
            return en_table[k]

    return key