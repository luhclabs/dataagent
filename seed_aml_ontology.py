#!/usr/bin/env python3
"""
Banking Anti-Money Laundering (AML) Operational Ontology Demo Seeder for OpenMetadata.

Seeds all 8 modules in 100% English (zero external dependencies — Python 3 stdlib only):
  1. Organization & Governance (Users, Teams, Policies, Domains & Sub-domains)
  2. Classifications & Tags (OntologyRole, AML_Compliance, RiskTier, DataLayer)
  3. Custom Properties (Ontology structural metadata on GlossaryTerm, Table, APIEndpoint)
  4. Semantic Layer (3 Glossaries with RDF/OWL namespaces, 24 Terms w/ IRIs & relations, 4 Metrics)
  5. Physical Backing Datasets (6 Services, 19 Tables w/ PK/FK, Sample Data, Profiles, 3 Kafka Topics)
  6. Kinetic / Execution Layer (4 Pipelines w/ statuses, 3 ML Models, 5 Action APIs, 3 Dashboards + Charts)
  7. Lineage & Data Products (3 Data Products + End-to-End Table & Column-Level Lineage)
  8. Data Quality & Observability (Test Suites, 10 Test Cases, Realistic Pass/Fail Results)

Usage:
  export OM_URL="http://localhost:8585"
  export OM_TOKEN="<your-openmetadata-jwt-token>"
  python3 seed_aml_ontology.py

Or with username/password login (defaults to admin@open-metadata.org / admin):
  python3 seed_aml_ontology.py --url http://localhost:8585 --email admin@open-metadata.org --password admin
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Lightweight OpenMetadata REST API Client (stdlib only)
# ---------------------------------------------------------------------------


class OpenMetadataClient:
    def __init__(self, base_url: str, token: Optional[str] = None, timeout: int = 30):
        base = base_url.rstrip("/")
        if not base.endswith("/api/v1"):
            base = f"{base}/api/v1"
        self.base_url = base
        self.token = token
        self.timeout = timeout
        self.stats = {"ok": 0, "warn": 0, "fail": 0}

    def login(self, email: str, password: str) -> str:
        encoded_pw = base64.b64encode(password.encode("utf-8")).decode("utf-8")
        resp = self.request("POST", "/users/login", {"email": email, "password": encoded_pw})
        token = resp.get("accessToken")
        if not token:
            raise RuntimeError(f"Login failed: unexpected response {resp}")
        self.token = token
        return token

    def request(
        self,
        method: str,
        path: str,
        payload: Optional[Any] = None,
        content_type: str = "application/json",
    ) -> Any:
        url = f"{self.base_url}{path}"
        headers = {"Accept": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        data = None
        if payload is not None:
            headers["Content-Type"] = content_type
            data = json.dumps(payload).encode("utf-8")

        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"HTTP {e.code} {method} {path}: {body}") from e

    def safe_put(self, label: str, path: str, payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        try:
            res = self.request("PUT", path, payload)
            self.stats["ok"] += 1
            print(f"  [OK]   {label}")
            return res
        except Exception as e:
            # Fallback to POST if PUT is not supported on this endpoint/version
            try:
                res = self.request("POST", path, payload)
                self.stats["ok"] += 1
                print(f"  [OK]   {label}")
                return res
            except Exception as e2:
                if "409" in str(e2) or "already exists" in str(e2).lower():
                    self.stats["warn"] += 1
                    print(f"  [SKIP] {label} (already exists)")
                    return None
                self.stats["fail"] += 1
                print(f"  [FAIL] {label} -> {e}")
                return None

    def get_by_name(self, path_prefix: str, fqn: str, fields: Optional[str] = None) -> Optional[Dict[str, Any]]:
        encoded = urllib.parse.quote(fqn, safe="")
        query = f"?fields={urllib.parse.quote(fields)}" if fields else ""
        try:
            return self.request("GET", f"{path_prefix}/name/{encoded}{query}")
        except Exception:
            return None

    def patch(self, label: str, path: str, ops: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        try:
            res = self.request("PATCH", path, ops, content_type="application/json-patch+json")
            self.stats["ok"] += 1
            print(f"  [OK]   {label}")
            return res
        except Exception as e:
            self.stats["fail"] += 1
            print(f"  [FAIL] {label} -> {e}")
            return None


def tag_label(fqn: str, source: str = "Classification") -> Dict[str, Any]:
    return {
        "tagFQN": fqn,
        "source": source,
        "labelType": "Manual",
        "state": "Confirmed",
    }


def gloss_label(fqn: str) -> Dict[str, Any]:
    return tag_label(fqn, source="Glossary")


def now_ms(offset_hours: float = 0) -> int:
    return int((time.time() + offset_hours * 3600) * 1000)


# ---------------------------------------------------------------------------
# MODULE 1: Organization, Governance, Users, Teams, Policies, Domains
# ---------------------------------------------------------------------------


def seed_module_1_org_and_domains(om: OpenMetadataClient) -> Dict[str, Any]:
    print("\n=== MODULE 1: Organization, Governance & Domains ===")
    refs: Dict[str, Any] = {"teams": {}, "users": {}, "domains": {}}

    # Fetch root Organization team
    org_team = om.get_by_name("/teams", "Organization")
    org_id = org_team["id"] if org_team else None

    # Parent Department under Organization
    dept_payload: Dict[str, Any] = {
        "name": "AML_Compliance_Dept",
        "displayName": "AML & Financial Crime Compliance Department",
        "teamType": "Department",
        "description": "Enterprise business department overseeing Anti-Money Laundering (AML), Counter-Terrorist Financing (CTF), and sanctions governance.",
        "isJoinable": True,
    }
    if org_id:
        dept_payload["parents"] = [org_id]
    dept_res = om.safe_put("Team AML_Compliance_Dept", "/teams", dept_payload)
    if not dept_res:
        dept_res = om.get_by_name("/teams", "AML_Compliance_Dept")
    if dept_res:
        refs["teams"]["AML_Compliance_Dept"] = dept_res
    dept_id = dept_res["id"] if dept_res else org_id

    # Group teams (OpenMetadata requires teamType='Group' to own assets and hold direct users)
    group_teams = [
        ("AML_Compliance_Group", "AML Compliance Officers",
         "Compliance officers owning enterprise AML Ontology standards, regulatory monitoring policies, and KYC/sanctions governance."),
        ("FIU_Investigation_Team", "Financial Intelligence Unit (FIU)",
         "Specialized investigators handling escalated AML alerts, case link analysis, and Suspicious Activity Report (SAR/STR) filings."),
        ("Data_Engineering_Team", "AML Data & Ontology Engineering",
         "Platform engineering team responsible for real-time transaction streaming, entity resolution, and AML Ontology backing datasets."),
        ("Risk_Modeling_Team", "Financial Crime Risk Modeling",
         "Quantitative data science team developing dynamic customer risk scoring and Graph Neural Network (GNN) mule-ring detection models."),
    ]
    for name, display, desc in group_teams:
        payload: Dict[str, Any] = {
            "name": name,
            "displayName": display,
            "teamType": "Group",
            "description": desc,
            "isJoinable": True,
        }
        if dept_id:
            payload["parents"] = [dept_id]
        res = om.safe_put(f"Team {name}", "/teams", payload)
        if not res:
            res = om.get_by_name("/teams", name)
        if res:
            refs["teams"][name] = res

    users = [
        ("aml_officer", "Elena Vance (Chief AML Officer)", "aml.officer@meridianbank.demo", "AML_Compliance_Group",
         "Chief AML Compliance Officer with approval authority over SAR/STR filings and high-risk account actions."),
        ("aml_investigator", "Marcus Thorne (Senior FIU Investigator)", "aml.investigator@meridianbank.demo", "FIU_Investigation_Team",
         "Senior Financial Intelligence Unit investigator specializing in cross-border layering and structuring cases."),
        ("data_analyst", "Chloe Park (Business Data Analyst)", "data.analyst@meridianbank.demo", "Risk_Modeling_Team",
         "Analytics user restricted from viewing STR/SAR confidential tables and sensitive PII columns."),
        ("data_steward", "David Chen (AML Ontology Steward)", "data.steward@meridianbank.demo", "Data_Engineering_Team",
         "Data steward governing AML Ontology glossaries, semantic-to-physical mappings, and data quality SLAs."),
    ]
    for name, display, email, team_name, desc in users:
        team_obj = refs["teams"].get(team_name)
        payload = {
            "name": name,
            "displayName": display,
            "email": email,
            "description": desc,
            "teams": [team_obj["id"]] if team_obj else [],
        }
        res = om.safe_put(f"User {name}", "/users", payload)
        if not res:
            res = om.get_by_name("/users", name)
        if res:
            refs["users"][name] = res

    # Domains & Sub-domains
    aml_owner = [{"id": refs["teams"]["AML_Compliance_Group"]["id"], "type": "team"}] if "AML_Compliance_Group" in refs["teams"] else []
    eng_owner = [{"id": refs["teams"]["Data_Engineering_Team"]["id"], "type": "team"}] if "Data_Engineering_Team" in refs["teams"] else []
    fiu_owner = [{"id": refs["teams"]["FIU_Investigation_Team"]["id"], "type": "team"}] if "FIU_Investigation_Team" in refs["teams"] else []

    top_domains = [
        ("AML_Compliance", "AML & Financial Crime Compliance", "Aggregate", aml_owner,
         "Primary enterprise domain housing the Banking AML Operational Ontology, transaction monitoring, KYC/UBO intelligence, and regulatory SAR/STR reporting."),
        ("Core_Banking", "Core Banking Operations", "Source-aligned", eng_owner,
         "Upstream operational source domain providing customer CIF records, deposit accounts, payment ledgers, and digital channel telemetry."),
    ]
    for name, display, dtype, owners, desc in top_domains:
        res = om.safe_put(f"Domain {name}", "/domains", {
            "name": name,
            "displayName": display,
            "domainType": dtype,
            "description": desc,
            "owners": owners,
        })
        if not res:
            res = om.get_by_name("/domains", name)
        if res:
            refs["domains"][name] = res

    sub_domains = [
        ("AML_Monitoring", "Transaction Monitoring & Alerts", "Consumer-aligned", "AML_Compliance", aml_owner,
         "Real-time and batch suspicious transaction detection covering structuring, rapid movement, and mule networks."),
        ("AML_Investigation", "Case Investigation & SAR Filing", "Consumer-aligned", "AML_Compliance", fiu_owner,
         "FIU case management, link analysis, account restriction actions, and FinCEN/FATF regulatory reporting."),
        ("KYC_CDD", "KYC, CDD & Watchlist Screening", "Source-aligned", "AML_Compliance", aml_owner,
         "Customer Due Diligence (CDD), Enhanced Due Diligence (EDD), Ultimate Beneficial Ownership (UBO) resolution, and OFAC/PEP screening."),
    ]
    for name, display, dtype, parent_fqn, owners, desc in sub_domains:
        res = om.safe_put(f"Sub-domain {name}", "/domains", {
            "name": name,
            "displayName": display,
            "domainType": dtype,
            "description": desc,
            "parent": parent_fqn,
            "owners": owners,
        })
        if not res:
            res = om.get_by_name("/domains", f"{parent_fqn}.{name}")
        if res:
            refs["domains"][name] = res

    return refs


# ---------------------------------------------------------------------------
# MODULE 2: Classifications & Tags
# ---------------------------------------------------------------------------


def seed_module_2_classifications(om: OpenMetadataClient) -> None:
    print("\n=== MODULE 2: Classifications & Tags ===")
    classifications = [
        ("OntologyRole", "Ontology Role", False,
         "Classifies each metadata asset by its structural role within the Operational Ontology architecture.",
         [
             ("ObjectType", "Object Type", "Core business entity representation (semantic concept or backing object table)."),
             ("LinkType", "Link Type", "Directed or undirected semantic relationship connecting two Ontology Object Types."),
             ("ActionType", "Action Type", "Operational write-back API or workflow mutating business object state."),
             ("RuleOrLogic", "Rule / Function / Model", "Detection rule, pipeline logic, metric, or ML model operating on Ontology objects."),
             ("BackingDataset", "Backing Dataset", "Raw or staging upstream source dataset feeding Ontology object tables."),
         ]),
        ("AML_Compliance", "AML Regulatory Compliance", False,
         "Regulatory and statutory compliance markers aligned with BSA/FinCEN, FATF Recommendations, and OFAC sanctions.",
         [
             ("FinCEN_Reportable", "FinCEN / Regulatory Reportable", "Mandatory data element required for CTR or SAR/STR regulatory submission."),
             ("FATF_CDD", "FATF Customer Due Diligence", "Core KYC, EDD, and Beneficial Ownership (UBO) attributes per FATF Rec. 10 & 24."),
             ("STR_Confidential", "SAR/STR Confidential (Anti-Tipping-Off)", "Strictly confidential investigation/SAR data subject to federal anti-tipping-off prohibition."),
             ("Sanctions_Critical", "OFAC / UN Sanctions Critical", "Mission-critical sanctions and PEP screening data requiring strict 24h freshness SLA."),
         ]),
        ("RiskTier", "AML Risk Tier", True,
         "Inherent financial crime risk classification for business entities, jurisdictions, and datasets.",
         [
             ("High_Risk", "High Risk", "Elevated money laundering or terrorist financing exposure requiring EDD and tight monitoring."),
             ("Medium_Risk", "Medium Risk", "Standard enhanced monitoring tier."),
             ("Low_Risk", "Low Risk", "Simplified due diligence (SDD) low-risk tier."),
             ("Prohibited", "Prohibited / Sanctioned", "Sanctioned entity or jurisdiction strictly blocked from transacting."),
         ]),
        ("DataLayer", "Data Architecture Layer", True,
         "Medallion and Ontology storage layer designation across the enterprise AML platform.",
         [
             ("ODS_Source", "ODS Source Layer", "Raw operational data store ingested from core banking and external feeds."),
             ("Ontology_Object", "Ontology Object Layer", "Curated, entity-resolved canonical tables backing Ontology Object Types."),
             ("Ontology_Link", "Ontology Link Layer", "Many-to-many relationship bridge tables backing Ontology Link Types."),
             ("ADS_App", "Application & Analytics Layer", "Downstream BI, workbench views, and operational decisioning surfaces."),
         ]),
    ]

    for cls_name, cls_display, exclusive, cls_desc, tags in classifications:
        om.safe_put(f"Classification {cls_name}", "/classifications", {
            "name": cls_name,
            "displayName": cls_display,
            "description": cls_desc,
            "mutuallyExclusive": exclusive,
        })
        for tag_name, tag_display, tag_desc in tags:
            om.safe_put(f"Tag {cls_name}.{tag_name}", "/tags", {
                "classification": cls_name,
                "name": tag_name,
                "displayName": tag_display,
                "description": tag_desc,
            })

    # Anti-Tipping-Off Policy (created AFTER AML_Compliance.STR_Confidential tag exists)
    policy_payload = {
        "name": "AML_STR_Confidential_Policy",
        "displayName": "AML SAR/STR Anti-Tipping-Off Policy",
        "description": (
            "Enforces regulatory anti-tipping-off controls under BSA/FinCEN rules. Restricts access to "
            "assets tagged with `AML_Compliance.STR_Confidential` strictly to FIU and Compliance officers."
        ),
        "enabled": True,
        "rules": [
            {
                "name": "DenyNonFIUOnSTRConfidential",
                "description": "Deny viewing sample data and queries on STR_Confidential assets unless user belongs to FIU or AML Compliance.",
                "resources": ["table", "dashboard"],
                "operations": ["ViewSampleData", "ViewQueries"],
                "effect": "deny",
                "condition": "matchAnyTag('AML_Compliance.STR_Confidential') && !inAnyTeam('FIU_Investigation_Team', 'AML_Compliance_Group')",
            }
        ],
    }
    om.safe_put("Policy AML_STR_Confidential_Policy", "/policies", policy_payload)


# ---------------------------------------------------------------------------
# MODULE 3: Custom Properties (Ontology Meta-Model Extension)
# ---------------------------------------------------------------------------


def seed_module_3_custom_properties(om: OpenMetadataClient) -> bool:
    print("\n=== MODULE 3: Custom Properties (Ontology Meta-Model) ===")
    string_type = om.get_by_name("/metadata/types", "string")
    enum_type = om.get_by_name("/metadata/types", "enum")
    if not string_type or not enum_type:
        print("  [WARN] Could not resolve primitive string/enum metadata types; skipping custom properties.")
        return False

    str_ref = {"id": string_type["id"], "type": "type", "name": "string"}
    enum_ref = {"id": enum_type["id"], "type": "type", "name": "enum"}

    def add_prop(entity_type_name: str, prop: Dict[str, Any]) -> None:
        etype = om.get_by_name("/metadata/types", entity_type_name, fields="customProperties")
        if not etype:
            print(f"  [WARN] Metadata type '{entity_type_name}' not found.")
            return
        existing = {cp.get("name") for cp in (etype.get("customProperties") or [])}
        if prop["name"] in existing:
            om.stats["warn"] += 1
            print(f"  [SKIP] CustomProperty {entity_type_name}.{prop['name']} (already exists)")
            return
        om.safe_put(
            f"CustomProperty {entity_type_name}.{prop['name']}",
            f"/metadata/types/{etype['id']}",
            prop,
        )

    # GlossaryTerm custom properties (Object & Link meta-attributes)
    for name, display, desc in [
        ("ontologyApiName", "Ontology API Name", "Canonical programmatic identifier of the Ontology Object or Link Type (e.g., Customer, OWNS_ACCOUNT)."),
        ("primaryKeyProperty", "Primary Key Property", "Canonical primary key attribute for an Ontology Object Type (e.g., customer_id)."),
        ("titleProperty", "Display Title Property", "Human-readable title attribute rendered on object cards and graph nodes (e.g., full_name)."),
        ("linkSourceObject", "Link Source Object", "Source Object Type API name for an Ontology Link Type."),
        ("linkTargetObject", "Link Target Object", "Target Object Type API name for an Ontology Link Type."),
    ]:
        add_prop("glossaryTerm", {
            "name": name,
            "displayName": display,
            "description": desc,
            "propertyType": str_ref,
        })

    add_prop("glossaryTerm", {
        "name": "linkCardinality",
        "displayName": "Link Cardinality",
        "description": "Relationship multiplicity between source and target Ontology objects.",
        "propertyType": enum_ref,
        "customPropertyConfig": {"config": {"multiSelect": False, "values": ["ONE_TO_ONE", "ONE_TO_MANY", "MANY_TO_MANY"]}},
    })

    # Table custom properties (Backing dataset metadata)
    add_prop("table", {
        "name": "mappedObjectType",
        "displayName": "Mapped Ontology Type",
        "description": "Ontology ObjectType or LinkType API name backed by this physical table.",
        "propertyType": str_ref,
    })
    add_prop("table", {
        "name": "syncMode",
        "displayName": "Ontology Sync Mode",
        "description": "Latency tier for synchronizing physical table updates into the Operational Ontology index.",
        "propertyType": enum_ref,
        "customPropertyConfig": {"config": {"multiSelect": False, "values": ["REALTIME_CDC", "NEAR_REALTIME", "T_PLUS_1_BATCH"]}},
    })
    add_prop("table", {
        "name": "entityResolutionEnabled",
        "displayName": "Entity Resolution Enabled",
        "description": "Indicates whether probabilistic/deterministic entity resolution deduplicates records in this table.",
        "propertyType": enum_ref,
        "customPropertyConfig": {"config": {"multiSelect": False, "values": ["YES", "NO"]}},
    })

    # APIEndpoint custom properties (Action governance)
    add_prop("apiEndpoint", {
        "name": "targetObjectType",
        "displayName": "Target Ontology Object",
        "description": "Primary Ontology Object Type mutated by executing this Action endpoint.",
        "propertyType": str_ref,
    })
    add_prop("apiEndpoint", {
        "name": "actionRiskLevel",
        "displayName": "Action Risk Level",
        "description": "Operational risk & approval gate required to invoke this Ontology Action.",
        "propertyType": enum_ref,
        "customPropertyConfig": {"config": {"multiSelect": False, "values": ["LOW", "MEDIUM", "HIGH_APPROVAL_REQUIRED"]}},
    })
    return True


# ---------------------------------------------------------------------------
# MODULE 4: Glossaries, Ontology Object/Link/Typology Terms & Metrics
# ---------------------------------------------------------------------------


def seed_module_4_semantic_layer(om: OpenMetadataClient, refs: Dict[str, Any], has_cp: bool) -> None:
    print("\n=== MODULE 4: Semantic Layer (Glossaries, Ontology Terms & Metrics) ===")
    aml_owners = [{"id": refs["teams"]["AML_Compliance_Group"]["id"], "type": "team"}] if "AML_Compliance_Group" in refs["teams"] else []
    steward_owners = [{"id": refs["users"]["data_steward"]["id"], "type": "user"}] if "data_steward" in refs["users"] else aml_owners

    glossaries = [
        ("AML_Ontology_Objects", "AML Ontology — Object Types",
         "Canonical semantic definitions of the 9 core business Object Types in the Banking Anti-Money Laundering Operational Ontology.",
         "https://ontology.meridianbank.demo/aml/objects#"),
        ("AML_Ontology_Links", "AML Ontology — Link Types",
         "Semantic relationship graph definitions (Link Types) connecting AML Ontology Object Types with explicit cardinality and directionality.",
         "https://ontology.meridianbank.demo/aml/links#"),
        ("AML_Patterns_And_Metrics", "AML Typologies & Compliance Rules",
         "Standardized money laundering typologies, behavioral red-flag patterns, and FATF/BSA monitoring rules.",
         "https://ontology.meridianbank.demo/aml/patterns#"),
    ]

    for g_name, g_display, g_desc, ns_iri in glossaries:
        payload: Dict[str, Any] = {
            "name": g_name,
            "displayName": g_display,
            "description": g_desc,
            "owners": steward_owners,
            "domains": ["AML_Compliance"],
        }
        om.safe_put(f"Glossary {g_name}", "/glossaries", payload)

    # 4.1 Object Types (9 core objects)
    object_terms = [
        ("Customer", "Customer (Individual & Corporate)",
         "Canonical entity-resolved banking customer encompassing both retail individuals and legal corporate entities. Captures KYC verification status, dynamic risk rating, PEP status, and jurisdictional exposure.",
         ["Client", "Account Holder", "KYC Subject"],
         [tag_label("OntologyRole.ObjectType"), tag_label("AML_Compliance.FATF_CDD")],
         {"ontologyApiName": "Customer", "primaryKeyProperty": "customer_id", "titleProperty": "full_name"}),
        ("Account", "Bank Account",
         "Financial deposit, checking, wire, or multi-currency settlement account maintained by a Customer. Tracks operational restriction states (ACTIVE, CREDIT_ONLY, FROZEN, CLOSED) controlled by AML Actions.",
         ["Deposit Account", "Settlement Account"],
         [tag_label("OntologyRole.ObjectType"), tag_label("AML_Compliance.FinCEN_Reportable")],
         {"ontologyApiName": "Account", "primaryKeyProperty": "account_id", "titleProperty": "account_no"}),
        ("Transaction", "Financial Transaction",
         "Atomic movement of value across internal or cross-border payment rails (Wire/SWIFT, ACH, Cash Deposit, Card, Internal Transfer), normalized to USD equivalent for real-time AML rule evaluation.",
         ["Payment", "Wire Transfer", "Ledger Entry"],
         [tag_label("OntologyRole.ObjectType"), tag_label("AML_Compliance.FinCEN_Reportable")],
         {"ontologyApiName": "Transaction", "primaryKeyProperty": "txn_id", "titleProperty": "txn_id"}),
        ("Counterparty", "External Counterparty",
         "External beneficiary or originator organization/individual outside the bank, identified via SWIFT/BIC routing codes and evaluated against FATF high-risk and offshore tax-haven jurisdictions.",
         ["Beneficiary", "Originator", "External Party"],
         [tag_label("OntologyRole.ObjectType")],
         {"ontologyApiName": "Counterparty", "primaryKeyProperty": "counterparty_id", "titleProperty": "entity_name"}),
        ("DeviceAndNetwork", "Device & Network Fingerprint",
         "Digital channel telemetry object capturing browser/mobile device fingerprint, IP address, and geolocation. Critical for uncovering coordinated mule account rings controlled by a single operator.",
         ["Digital Footprint", "Device Fingerprint", "Session IP"],
         [tag_label("OntologyRole.ObjectType")],
         {"ontologyApiName": "DeviceAndNetwork", "primaryKeyProperty": "device_id", "titleProperty": "device_fingerprint"}),
        ("WatchlistEntity", "Sanctions & PEP Watchlist Entity",
         "Authoritative sanctioned individual, corporate entity, vessel, or Politically Exposed Person (PEP) ingested from OFAC SDN, UN Security Council, EU, and HMT regulatory lists.",
         ["Sanctions Entry", "PEP List Entity", "OFAC SDN"],
         [tag_label("OntologyRole.ObjectType"), tag_label("AML_Compliance.Sanctions_Critical")],
         {"ontologyApiName": "WatchlistEntity", "primaryKeyProperty": "watchlist_id", "titleProperty": "entity_name"}),
        ("AMLAlert", "AML Monitoring Alert",
         "Automated suspicious-activity signal generated by real-time Flink rules, watchlist fuzzy matching, or GNN models requiring Level-1 triage or escalation to an Investigation Case.",
         ["Compliance Alert", "TM Alert", "Red Flag Signal"],
         [tag_label("OntologyRole.ObjectType"), tag_label("RiskTier.High_Risk")],
         {"ontologyApiName": "AMLAlert", "primaryKeyProperty": "alert_id", "titleProperty": "rule_code"}),
        ("InvestigationCase", "AML Investigation Case",
         "Formal Financial Intelligence Unit (FIU) investigative dossier aggregating correlated AML Alerts, fund-flow graphs, UBO structures, investigator notes, and disposition decisions under regulatory SLA.",
         ["FIU Case", "Compliance Dossier", "AML Case"],
         [tag_label("OntologyRole.ObjectType"), tag_label("AML_Compliance.STR_Confidential")],
         {"ontologyApiName": "InvestigationCase", "primaryKeyProperty": "case_id", "titleProperty": "case_id"}),
        ("STRReport", "Suspicious Activity / Transaction Report (SAR/STR)",
         "Statutory regulatory filing submitted to FinCEN / national FIU detailing confirmed suspicious money laundering or terrorist financing activity. Subject to strict anti-tipping-off confidentiality.",
         ["SAR", "STR", "FinCEN Filing"],
         [tag_label("OntologyRole.ObjectType"), tag_label("AML_Compliance.STR_Confidential"), tag_label("AML_Compliance.FinCEN_Reportable")],
         {"ontologyApiName": "STRReport", "primaryKeyProperty": "str_id", "titleProperty": "regulator_ref_no"}),
    ]

    for name, display, desc, synonyms, tags, ext in object_terms:
        payload: Dict[str, Any] = {
            "glossary": "AML_Ontology_Objects",
            "name": name,
            "displayName": display,
            "description": desc,
            "synonyms": synonyms,
            "tags": tags,
            "owners": steward_owners,
            "iri": f"https://ontology.meridianbank.demo/aml/objects#{name}",
        }
        if has_cp:
            payload["extension"] = ext
        res = om.safe_put(f"GlossaryTerm Object:{name}", "/glossaryTerms", payload)
        if res is None:
            payload.pop("iri", None)
            om.safe_put(f"GlossaryTerm Object:{name} (retry without iri)", "/glossaryTerms", payload)

    # 4.2 Link Types (10 core relationships — connected to Object Types via relatedTerms)
    link_terms = [
        ("OWNS_ACCOUNT", "Owns Account (Customer -> Account)",
         "Directed 1:N ownership relationship linking a canonical Customer to one or more held Bank Accounts.",
         "Customer", "Account", "ONE_TO_MANY",
         ["AML_Ontology_Objects.Customer", "AML_Ontology_Objects.Account"]),
        ("BENEFICIAL_OWNER_OF", "Beneficial Owner Of (UBO -> Corporate)",
         "Multi-hop M:N ownership and control relationship tracing Ultimate Beneficial Owners (UBOs) through holding and shell company layers.",
         "Customer", "Customer", "MANY_TO_MANY",
         ["AML_Ontology_Objects.Customer"]),
        ("INITIATES_TXN", "Initiates Transaction (Account -> Transaction)",
         "Directed 1:N fund outflow relationship identifying the originating Account debiting a Financial Transaction.",
         "Account", "Transaction", "ONE_TO_MANY",
         ["AML_Ontology_Objects.Account", "AML_Ontology_Objects.Transaction"]),
        ("RECEIVES_TXN", "Receives Transaction (Transaction -> Counterparty/Account)",
         "Directed N:1 fund inflow relationship identifying the beneficiary Account or External Counterparty receiving settled funds.",
         "Transaction", "Counterparty", "ONE_TO_MANY",
         ["AML_Ontology_Objects.Transaction", "AML_Ontology_Objects.Counterparty", "AML_Ontology_Objects.Account"]),
        ("USES_DEVICE", "Uses Device (Customer <-> DeviceAndNetwork)",
         "Many-to-many digital access link binding Customers to Devices/IPs; high fan-in reveals mule rings controlled by one actor.",
         "Customer", "DeviceAndNetwork", "MANY_TO_MANY",
         ["AML_Ontology_Objects.Customer", "AML_Ontology_Objects.DeviceAndNetwork"]),
        ("MATCHES_WATCHLIST", "Matches Watchlist (Customer -> WatchlistEntity)",
         "Probabilistic entity-matching link connecting a Customer or Counterparty to an OFAC/UN/PEP Watchlist Entry with a similarity score.",
         "Customer", "WatchlistEntity", "MANY_TO_MANY",
         ["AML_Ontology_Objects.Customer", "AML_Ontology_Objects.WatchlistEntity"]),
        ("TRIGGERS_ALERT", "Triggers Alert (Transaction -> AMLAlert)",
         "Many-to-many evidence link connecting the specific Transactions that triggered an automated AML Monitoring Alert.",
         "Transaction", "AMLAlert", "MANY_TO_MANY",
         ["AML_Ontology_Objects.Transaction", "AML_Ontology_Objects.AMLAlert"]),
        ("AGGREGATED_INTO_CASE", "Aggregated Into Case (AMLAlert -> InvestigationCase)",
         "Directed N:1 consolidation link grouping correlated AML Alerts into a single FIU Investigation Case.",
         "AMLAlert", "InvestigationCase", "ONE_TO_MANY",
         ["AML_Ontology_Objects.AMLAlert", "AML_Ontology_Objects.InvestigationCase"]),
        ("GENERATES_STR", "Generates SAR/STR (InvestigationCase -> STRReport)",
         "Directed 1:N statutory audit link connecting an escalated Investigation Case to one or more submitted SAR/STR Filings.",
         "InvestigationCase", "STRReport", "ONE_TO_MANY",
         ["AML_Ontology_Objects.InvestigationCase", "AML_Ontology_Objects.STRReport"]),
        ("RELATED_PARTY", "Related Party (Customer <-> Customer)",
         "Undirected M:N association capturing family ties, shared residential addresses, guarantors, or common signatories between Customers.",
         "Customer", "Customer", "MANY_TO_MANY",
         ["AML_Ontology_Objects.Customer"]),
    ]

    for name, display, desc, src, tgt, card, related in link_terms:
        payload = {
            "glossary": "AML_Ontology_Links",
            "name": name,
            "displayName": display,
            "description": desc,
            "tags": [tag_label("OntologyRole.LinkType")],
            "relatedTerms": related,
            "owners": steward_owners,
            "iri": f"https://ontology.meridianbank.demo/aml/links#{name}",
        }
        if has_cp:
            payload["extension"] = {
                "ontologyApiName": name,
                "linkSourceObject": src,
                "linkTargetObject": tgt,
                "linkCardinality": [card],
            }
        res = om.safe_put(f"GlossaryTerm Link:{name}", "/glossaryTerms", payload)
        if res is None:
            payload.pop("iri", None)
            if has_cp:
                payload["extension"]["linkCardinality"] = card
            om.safe_put(f"GlossaryTerm Link:{name} (compat retry)", "/glossaryTerms", payload)

    # 4.3 AML Typologies (5 behavioral laundering patterns)
    typologies = [
        ("Structuring_Smurfing", "Structuring / Smurfing",
         "Deliberately splitting cash deposits or wire transfers into multiple smaller transactions just below the $10,000 BSA Currency Transaction Report (CTR) threshold within a rolling 24–72 hour window.",
         ["Smurfing", "Threshold Avoidance", "Split Deposits"],
         ["AML_Ontology_Objects.Transaction", "AML_Ontology_Objects.AMLAlert"]),
        ("Rapid_Fund_Movement", "Rapid Fund Movement (Pass-Through)",
         "Funds credited into an account are rapidly dispersed (>85% within 48 hours) to unrelated accounts or offshore beneficiaries, leaving near-zero residual balance.",
         ["Pass-Through Account", "Layering Velocity"],
         ["AML_Ontology_Objects.Account", "AML_Ontology_Objects.Transaction"]),
        ("Round_Tripping", "Round-Tripping / Circular Flows",
         "Funds exit through offshore shell entities and cycle back to the originating beneficial owner disguised as legitimate trade revenue, loans, or foreign direct investment.",
         ["Circular Transfer", "U-Turn Laundering"],
         ["AML_Ontology_Objects.Transaction", "AML_Ontology_Objects.Counterparty"]),
        ("Shell_Company_Layering", "Shell Company UBO Layering",
         "Multi-layered corporate ownership chains spanning secrecy jurisdictions designed to obscure the true Ultimate Beneficial Owner (UBO) and PEP connections.",
         ["Offshore Layering", "Opaque Corporate Vehicle"],
         ["AML_Ontology_Objects.Customer", "AML_Ontology_Links.BENEFICIAL_OWNER_OF"]),
        ("Mule_Account_Network", "Coordinated Mule Account Ring",
         "Network of seemingly unrelated retail accounts sharing common device fingerprints, IP addresses, or funding funnels used to aggregate and launder illicit proceeds.",
         ["Money Mule Ring", "Funnel Accounts"],
         ["AML_Ontology_Objects.DeviceAndNetwork", "AML_Ontology_Links.USES_DEVICE"]),
    ]

    for name, display, desc, synonyms, related in typologies:
        payload = {
            "glossary": "AML_Patterns_And_Metrics",
            "name": name,
            "displayName": display,
            "description": desc,
            "synonyms": synonyms,
            "relatedTerms": related,
            "tags": [tag_label("OntologyRole.RuleOrLogic"), tag_label("RiskTier.High_Risk")],
            "owners": aml_owners,
            "iri": f"https://ontology.meridianbank.demo/aml/patterns#{name}",
        }
        res = om.safe_put(f"GlossaryTerm Pattern:{name}", "/glossaryTerms", payload)
        if res is None:
            payload.pop("iri", None)
            om.safe_put(f"GlossaryTerm Pattern:{name} (compat retry)", "/glossaryTerms", payload)

    # 4.4 Governance & Monitoring Metrics
    metrics = [
        ("BSA_CTR_Threshold_USD", "BSA CTR Reporting Threshold (USD)",
         "Statutory single-day aggregate cash/currency transaction threshold ($10,000 USD) under the Bank Secrecy Act used to calibrate Structuring detection rules.",
         "SUM", "DOLLARS", "DAY",
         "SELECT customer_id, SUM(amount_usd) AS daily_total_usd FROM aml_ontology_objects.obj_transaction WHERE channel IN ('CASH','WIRE') GROUP BY customer_id, DATE(txn_timestamp) HAVING SUM(amount_usd) >= 10000"),
        ("Pass_Through_Ratio", "Account Pass-Through Velocity Ratio",
         "Ratio of outbound transfers to inbound deposits within a rolling 48-hour window. Values between 0.85 and 1.05 on high volume signal Rapid Fund Movement.",
         "RATIO", "PERCENTAGE", "DAY",
         "SELECT account_id, SUM(outbound_usd) / NULLIF(SUM(inbound_usd), 0) AS pass_through_ratio FROM aml_ontology_objects.obj_transaction GROUP BY account_id"),
        ("Alert_False_Positive_Rate", "AML Alert False Positive Rate",
         "Percentage of closed AML monitoring alerts dismissed as false positives during Level-1 triage. Tracked to measure rule precision and ML triage effectiveness.",
         "PERCENTAGE", "PERCENTAGE", "MONTH",
         "SELECT COUNT(CASE WHEN status = 'CLOSED_FALSE_POSITIVE' THEN 1 END) * 100.0 / NULLIF(COUNT(*), 0) FROM aml_ontology_objects.obj_aml_alert"),
        ("SAR_Conversion_Rate", "Investigation-to-SAR Conversion Rate",
         "Percentage of completed FIU Investigation Cases resulting in a regulatory SAR/STR filing to FinCEN.",
         "PERCENTAGE", "PERCENTAGE", "MONTH",
         "SELECT COUNT(DISTINCT s.case_id) * 100.0 / NULLIF(COUNT(DISTINCT c.case_id), 0) FROM aml_ontology_objects.obj_investigation_case c LEFT JOIN aml_ontology_objects.obj_str_report s ON c.case_id = s.case_id"),
    ]
    for name, display, desc, mtype, uom, gran, sql in metrics:
        om.safe_put(f"Metric {name}", "/metrics", {
            "name": name,
            "displayName": display,
            "description": desc,
            "metricType": mtype,
            "unitOfMeasurement": uom,
            "granularity": gran,
            "metricExpression": {"code": sql, "language": "SQL"},
            "owners": aml_owners,
            "domains": ["AML_Compliance.AML_Monitoring"],
            "tags": [tag_label("OntologyRole.RuleOrLogic")],
        })


# ---------------------------------------------------------------------------
# MODULE 5: Services, Databases, Schemas, 19 Tables + Sample Data + Topics
# ---------------------------------------------------------------------------


def col(
    name: str,
    dtype: str,
    desc: str,
    length: Optional[int] = None,
    constraint: Optional[str] = None,
    tags: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    c: Dict[str, Any] = {"name": name, "dataType": dtype, "description": desc}
    if length is not None:
        c["dataLength"] = length
    elif dtype in ("VARCHAR", "CHAR"):
        c["dataLength"] = 256
    if constraint:
        c["constraint"] = constraint
    if tags:
        c["tags"] = tags
    return c


def seed_module_5_data_assets(om: OpenMetadataClient, refs: Dict[str, Any], has_cp: bool) -> Dict[str, Dict[str, Any]]:
    print("\n=== MODULE 5: Physical Data Assets (Services, 19 Tables, Sample Data, Profiles & Kafka Topics) ===")
    created_tables: Dict[str, Dict[str, Any]] = {}

    eng_owners = [{"id": refs["teams"]["Data_Engineering_Team"]["id"], "type": "team"}] if "Data_Engineering_Team" in refs["teams"] else []
    aml_owners = [{"id": refs["teams"]["AML_Compliance_Group"]["id"], "type": "team"}] if "AML_Compliance_Group" in refs["teams"] else []
    fiu_owners = [{"id": refs["teams"]["FIU_Investigation_Team"]["id"], "type": "team"}] if "FIU_Investigation_Team" in refs["teams"] else []

    # 5.0 Create all 6 Services
    om.safe_put("DatabaseService bank_data_platform", "/services/databaseServices", {
        "name": "bank_data_platform",
        "displayName": "Meridian Enterprise AML Data Platform",
        "description": "Cloud analytical warehouse hosting Core Banking ODS feeds and curated AML Operational Ontology backing tables.",
        "serviceType": "Postgres",
        "connection": {
            "config": {
                "type": "Postgres",
                "username": "aml_readonly",
                "hostPort": "aml-dw.internal.meridianbank.demo:5432",
                "database": "enterprise_aml_dw",
            }
        },
        "owners": eng_owners,
        "domains": ["AML_Compliance"],
    })

    om.safe_put("MessagingService aml_kafka_cluster", "/services/messagingServices", {
        "name": "aml_kafka_cluster",
        "displayName": "AML Real-Time Event Streaming (Kafka)",
        "description": "Low-latency Kafka backbone streaming real-time payment ledgers, triggered AML alerts, and Ontology Action audit events.",
        "serviceType": "Kafka",
        "connection": {
            "config": {
                "type": "Kafka",
                "bootstrapServers": "kafka-aml-01.internal.meridianbank.demo:9092",
            }
        },
        "owners": eng_owners,
        "domains": ["AML_Compliance.AML_Monitoring"],
    })

    om.safe_put("PipelineService aml_orchestrator", "/services/pipelineServices", {
        "name": "aml_orchestrator",
        "displayName": "AML Processing & Entity Resolution Orchestrator",
        "description": "Airflow and Flink orchestration platform executing entity resolution, real-time transaction monitoring, watchlist screening, and graph feature jobs.",
        "serviceType": "Airflow",
        "connection": {
            "config": {
                "type": "Airflow",
                "hostPort": "https://airflow-aml.internal.meridianbank.demo",
                "connection": {"type": "Backend"},
            }
        },
        "owners": eng_owners,
        "domains": ["AML_Compliance"],
    })

    om.safe_put("MlModelService aml_ml_platform", "/services/mlmodelServices", {
        "name": "aml_ml_platform",
        "displayName": "Financial Crime ML & Graph Intelligence Platform",
        "description": "MLflow model registry hosting customer risk scoring, GNN mule-ring detection, and alert triage models.",
        "serviceType": "Mlflow",
        "connection": {
            "config": {
                "type": "Mlflow",
                "trackingUri": "https://mlflow-aml.internal.meridianbank.demo",
                "registryUri": "https://mlflow-aml.internal.meridianbank.demo",
            }
        },
        "owners": eng_owners,
        "domains": ["AML_Compliance.AML_Monitoring"],
    })

    api_svc_payload = {
        "name": "aml_ontology_actions_api",
        "displayName": "AML Ontology Operational Actions Gateway",
        "description": "Governed REST API gateway executing operational write-back Actions against Core Banking, KYC workflows, Case Management, and FinCEN e-Filing.",
        "serviceType": "Rest",
        "owners": aml_owners,
        "domains": ["AML_Compliance.AML_Investigation"],
    }
    om.safe_put("ApiService aml_ontology_actions_api", "/services/apiServices", api_svc_payload)

    om.safe_put("DashboardService aml_workbench_bi", "/services/dashboardServices", {
        "name": "aml_workbench_bi",
        "displayName": "AML Compliance & FIU Investigation Workbench",
        "description": "Executive dashboards and interactive network-graph investigation views powered by the AML Ontology.",
        "serviceType": "Superset",
        "connection": {
            "config": {
                "type": "Superset",
                "hostPort": "https://bi-aml.internal.meridianbank.demo",
            }
        },
        "owners": fiu_owners,
        "domains": ["AML_Compliance.AML_Investigation"],
    })

    # 5.1 Database & 3 Schemas
    om.safe_put("Database enterprise_aml_dw", "/databases", {
        "name": "enterprise_aml_dw",
        "displayName": "Enterprise AML Warehouse",
        "description": "Unified analytical database housing Core Banking ODS tables and AML Operational Ontology Object/Link tables.",
        "service": "bank_data_platform",
        "owners": eng_owners,
        "domains": ["AML_Compliance"],
    })

    schemas = [
        ("ods_core_banking", "ODS Core Banking Sources", "Core_Banking", eng_owners,
         "Raw operational source tables replicated from Core Banking CIF, Account Master, Payment Ledger, Digital Channel Logs, and OFAC Watchlist feeds."),
        ("aml_ontology_objects", "AML Ontology — Object Tables", "AML_Compliance", aml_owners,
         "Entity-resolved, governance-certified tables backing the 9 canonical Object Types of the Banking AML Operational Ontology."),
        ("aml_ontology_links", "AML Ontology — Link Tables", "AML_Compliance", aml_owners,
         "Many-to-many graph edge tables backing Ownership (UBO), Device Sharing, Watchlist Hits, Alert Evidence, and Case Consolidation Link Types."),
    ]
    for s_name, s_display, dom, owners, desc in schemas:
        om.safe_put(f"Schema {s_name}", "/databaseSchemas", {
            "name": s_name,
            "displayName": s_display,
            "description": desc,
            "database": "bank_data_platform.enterprise_aml_dw",
            "owners": owners,
            "domains": [dom],
        })

    # Helper to create table + sample data + profile
    def create_table_bundle(
        schema: str,
        name: str,
        display: str,
        desc: str,
        domain: str,
        owners: List[Dict[str, Any]],
        tags: List[Dict[str, Any]],
        columns: List[Dict[str, Any]],
        constraints: Optional[List[Dict[str, Any]]] = None,
        extension: Optional[Dict[str, Any]] = None,
        sample_cols: Optional[List[str]] = None,
        sample_rows: Optional[List[List[Any]]] = None,
        row_count: int = 1000,
    ) -> None:
        fqn = f"bank_data_platform.enterprise_aml_dw.{schema}.{name}"
        payload: Dict[str, Any] = {
            "name": name,
            "displayName": display,
            "description": desc,
            "databaseSchema": f"bank_data_platform.enterprise_aml_dw.{schema}",
            "tableType": "Regular",
            "columns": columns,
            "owners": owners,
            "domains": [domain],
            "tags": tags,
        }
        if constraints:
            payload["tableConstraints"] = constraints
        if has_cp and extension:
            payload["extension"] = extension

        res = om.safe_put(f"Table {schema}.{name}", "/tables", payload)
        if not res and has_cp and extension:
            # Retry with scalar enum values if list enum rejected
            fixed_ext = {k: (v[0] if isinstance(v, list) and len(v) == 1 else v) for k, v in extension.items()}
            payload["extension"] = fixed_ext
            res = om.safe_put(f"Table {schema}.{name} (retry)", "/tables", payload)
        if not res:
            res = om.get_by_name("/tables", fqn)
        if not res:
            return

        created_tables[fqn] = res
        tid = res["id"]

        # Push Sample Data
        if sample_cols and sample_rows:
            om.safe_put(f"SampleData {name}", f"/tables/{tid}/sampleData", {
                "columns": sample_cols,
                "rows": sample_rows,
            })

        # Push Lightweight Table Profile so Profiler tab shows live stats
        om.safe_put(f"Profile {name}", f"/tables/{tid}/tableProfile", {
            "tableProfile": {
                "timestamp": now_ms(-1),
                "rowCount": row_count,
                "columnCount": len(columns),
            }
        })

    # ------------------------------------------------------------------
    # 5.2 Schema 1: ods_core_banking (5 Upstream Source Tables)
    # ------------------------------------------------------------------
    ods_tags = [tag_label("DataLayer.ODS_Source"), tag_label("OntologyRole.BackingDataset")]

    create_table_bundle(
        "ods_core_banking", "src_cif_customer", "Core Banking CIF Customer Master",
        "Raw Customer Information File (CIF) snapshot replicated via CDC from the Core Banking platform.",
        "Core_Banking", eng_owners, ods_tags,
        [
            col("cif_id", "VARCHAR", "Source core banking customer identifier.", 64, "PRIMARY_KEY"),
            col("entity_class", "VARCHAR", "INDIVIDUAL or CORPORATE.", 32),
            col("legal_name", "VARCHAR", "Legal full name or registered corporate title.", 256, tags=[tag_label("PII.NonSensitive")]),
            col("gov_id_number", "VARCHAR", "Passport, SSN, or Corporate Tax Registration ID.", 64, tags=[tag_label("PII.Sensitive")]),
            col("country_of_incorporation", "VARCHAR", "ISO-3166 alpha-2 country code.", 8),
            col("kyc_verified_flag", "BOOLEAN", "Raw KYC completion indicator."),
            col("pep_indicator", "BOOLEAN", "Self-declared or third-party Politically Exposed Person flag."),
            col("cdc_updated_at", "TIMESTAMP", "CDC extraction timestamp in UTC."),
        ],
        sample_cols=["cif_id", "entity_class", "legal_name", "gov_id_number", "country_of_incorporation", "kyc_verified_flag", "pep_indicator", "cdc_updated_at"],
        sample_rows=[
            ["CIF-900101", "INDIVIDUAL", "Viktor Kovalenko", "CY-P8849201", "CY", True, True, "2026-12-08T22:15:00Z"],
            ["CIF-900201", "CORPORATE", "Meridian Offshore Holdings Ltd", "KY-REG-77412", "KY", True, False, "2026-12-08T22:15:00Z"],
            ["CIF-900102", "INDIVIDUAL", "Daniel Brooks", "US-SSN-***-4412", "US", True, False, "2026-12-08T22:15:00Z"],
            ["CIF-900103", "INDIVIDUAL", "Sofia Mendes", "PT-ID-6629104", "PT", True, False, "2026-12-08T22:15:00Z"],
            ["CIF-900105", "INDIVIDUAL", "Hannah Chen", "US-SSN-***-8891", "US", True, False, "2026-12-08T22:15:00Z"],
        ],
        row_count=482500,
    )

    create_table_bundle(
        "ods_core_banking", "src_cbs_account", "Core Banking Account Master",
        "Raw deposit and settlement account registry replicated from Core Banking.",
        "Core_Banking", eng_owners, ods_tags,
        [
            col("acct_pk", "VARCHAR", "Core banking account surrogate key.", 64, "PRIMARY_KEY"),
            col("cif_id", "VARCHAR", "Owning CIF customer identifier.", 64),
            col("iban_or_acct_no", "VARCHAR", "Masked IBAN or account number.", 64, tags=[tag_label("PII.Sensitive")]),
            col("ccy_code", "VARCHAR", "ISO-4217 currency code.", 8),
            col("acct_status", "VARCHAR", "Operational status: ACTIVE, CREDIT_ONLY, FROZEN, CLOSED.", 32),
            col("opened_on", "DATE", "Account opening date."),
            col("ledger_balance_usd", "DECIMAL", "Current cleared balance in USD."),
        ],
        sample_cols=["acct_pk", "cif_id", "iban_or_acct_no", "ccy_code", "acct_status", "opened_on", "ledger_balance_usd"],
        sample_rows=[
            ["ACCT-3001", "CIF-900201", "KY88-MRDN-0009-3001", "USD", "ACTIVE", "2026-06-14", 4250.00],
            ["ACCT-2002", "CIF-900102", "US44-MRDN-0001-2002", "USD", "CREDIT_ONLY", "2026-09-02", 185.50],
            ["ACCT-2003", "CIF-900103", "US44-MRDN-0001-2003", "USD", "ACTIVE", "2026-09-03", 120.00],
            ["ACCT-2005", "CIF-900105", "US44-MRDN-0001-2005", "USD", "ACTIVE", "2022-03-18", 54200.00],
        ],
        row_count=712400,
    )

    create_table_bundle(
        "ods_core_banking", "src_cbs_txn_ledger", "Core Banking Payment & Transaction Ledger",
        "Immutable raw financial posting ledger covering SWIFT wires, ACH transfers, cash teller deposits, and internal book transfers.",
        "Core_Banking", eng_owners, ods_tags,
        [
            col("posting_id", "VARCHAR", "Unique core ledger posting ID.", 64, "PRIMARY_KEY"),
            col("debit_acct_pk", "VARCHAR", "Originating debit account ID.", 64),
            col("credit_acct_pk", "VARCHAR", "Destination internal account ID if on-us.", 64),
            col("ext_beneficiary_name", "VARCHAR", "External beneficiary party name on SWIFT/ACH.", 256),
            col("ext_swift_bic", "VARCHAR", "External counterparty bank SWIFT/BIC code.", 32),
            col("orig_amt", "DECIMAL", "Original transaction amount in posting currency."),
            col("orig_ccy", "VARCHAR", "ISO-4217 currency code.", 8),
            col("rail_channel", "VARCHAR", "Payment rail: CASH, WIRE_SWIFT, ACH, INTERNAL.", 32),
            col("posted_ts", "TIMESTAMP", "UTC settlement timestamp."),
        ],
        sample_cols=["posting_id", "debit_acct_pk", "credit_acct_pk", "ext_beneficiary_name", "ext_swift_bic", "orig_amt", "orig_ccy", "rail_channel", "posted_ts"],
        sample_rows=[
            ["TXN-88001", "ACCT-2002", "ACCT-3001", "Meridian Offshore Holdings Ltd", "MRDNKYKY", 9800.00, "USD", "CASH", "2026-12-09T08:12:00Z"],
            ["TXN-88002", "ACCT-2003", "ACCT-3001", "Meridian Offshore Holdings Ltd", "MRDNKYKY", 9750.00, "USD", "CASH", "2026-12-09T09:05:00Z"],
            ["TXN-88003", "ACCT-2004", "ACCT-3001", "Meridian Offshore Holdings Ltd", "MRDNKYKY", 9900.00, "USD", "CASH", "2026-12-09T10:18:00Z"],
            ["TXN-88004", "ACCT-3001", None, "Apex Maritime Ventures SA", "BCTOPAPA", 29200.00, "USD", "WIRE_SWIFT", "2026-12-09T11:45:00Z"],
            ["TXN-88005", "ACCT-2005", None, "Vanguard Index Fund", "BOFAUS3N", 4500.00, "USD", "ACH", "2026-12-09T12:00:00Z"],
        ],
        row_count=18450000,
    )

    create_table_bundle(
        "ods_core_banking", "src_ebank_login_log", "Digital Banking Session & Device Telemetry",
        "Authentication telemetry emitted by mobile and web banking gateways capturing device fingerprints and client IPs.",
        "Core_Banking", eng_owners, ods_tags,
        [
            col("session_id", "VARCHAR", "Authentication session UUID.", 64, "PRIMARY_KEY"),
            col("cif_id", "VARCHAR", "Authenticated customer CIF.", 64),
            col("device_fp_hash", "VARCHAR", "Hardware/browser fingerprint hash.", 128),
            col("client_ip", "VARCHAR", "Client IPv4/IPv6 address.", 64, tags=[tag_label("PII.Sensitive")]),
            col("geo_country_iso", "VARCHAR", "MaxMind GeoIP country code.", 8),
            col("login_ts", "TIMESTAMP", "UTC login timestamp."),
        ],
        sample_cols=["session_id", "cif_id", "device_fp_hash", "client_ip", "geo_country_iso", "login_ts"],
        sample_rows=[
            ["SESS-101", "CIF-900102", "fp_9a8f7c6e5d4b3a21", "185.220.101.42", "CY", "2026-12-09T08:05:11Z"],
            ["SESS-102", "CIF-900103", "fp_9a8f7c6e5d4b3a21", "185.220.101.42", "CY", "2026-12-09T08:58:02Z"],
            ["SESS-103", "CIF-900104", "fp_9a8f7c6e5d4b3a21", "185.220.101.42", "CY", "2026-12-09T10:11:47Z"],
            ["SESS-104", "CIF-900105", "fp_1b2c3d4e5f6a7b89", "73.162.44.19", "US", "2026-12-09T11:55:00Z"],
        ],
        row_count=42100000,
    )

    create_table_bundle(
        "ods_core_banking", "src_ext_ofac_watchlist", "External Sanctions & PEP Watchlist Feed",
        "Daily regulatory download of OFAC SDN, UN Consolidated Sanctions, EU Financial Sanctions, and global PEP directories.",
        "AML_Compliance.KYC_CDD", aml_owners,
        [tag_label("DataLayer.ODS_Source"), tag_label("OntologyRole.BackingDataset"), tag_label("AML_Compliance.Sanctions_Critical")],
        [
            col("ext_record_id", "VARCHAR", "External provider record ID.", 64, "PRIMARY_KEY"),
            col("list_source", "VARCHAR", "OFAC_SDN, UN_SC, EU_SANCTIONS, WORLD_CHECK_PEP.", 64),
            col("primary_name", "VARCHAR", "Primary listed individual or entity name.", 256),
            col("alias_names", "VARCHAR", "Semicolon-separated known aliases.", 512),
            col("program_code", "VARCHAR", "Sanctions program designation.", 64),
            col("ingested_at", "TIMESTAMP", "UTC feed ingestion timestamp."),
        ],
        sample_cols=["ext_record_id", "list_source", "primary_name", "alias_names", "program_code", "ingested_at"],
        sample_rows=[
            ["OFAC-44102", "OFAC_SDN", "Viktor A. Kovalenko", "V. Kovalenko; Victor Kovalenko", "EO-14024", "2026-12-07T03:00:00Z"],
            ["UN-11820", "UN_SC", "Crimson Shipping Corp", "Crimson Maritime Ltd", "UN-DPRK", "2026-12-07T03:00:00Z"],
            ["PEP-88219", "WORLD_CHECK_PEP", "Aleksei Morozov", "Alexey Morozov", "FOREIGN_PEP_TIER1", "2026-12-07T03:00:00Z"],
        ],
        row_count=185400,
    )

    # ------------------------------------------------------------------
    # 5.3 Schema 2: aml_ontology_objects (9 Canonical Object Tables)
    # ------------------------------------------------------------------
    S_OBJ = "bank_data_platform.enterprise_aml_dw.aml_ontology_objects"

    create_table_bundle(
        "aml_ontology_objects", "obj_customer", "Object: Customer",
        "Canonical Ontology Object table backing `AML_Ontology_Objects.Customer`. Entity-resolved across retail and corporate CIFs with dynamic ML risk scores and KYC/PEP attributes.",
        "AML_Compliance.KYC_CDD", aml_owners,
        [tag_label("DataLayer.Ontology_Object"), tag_label("OntologyRole.ObjectType"), tag_label("Tier.Tier1"),
         tag_label("AML_Compliance.FATF_CDD"), gloss_label("AML_Ontology_Objects.Customer")],
        [
            col("customer_id", "VARCHAR", "Canonical Ontology Object Primary Key for Customer.", 64, "PRIMARY_KEY"),
            col("customer_type", "VARCHAR", "INDIVIDUAL or CORPORATE.", 32),
            col("full_name", "VARCHAR", "Canonical display title for the Customer object.", 256, tags=[tag_label("PII.NonSensitive")]),
            col("id_number", "VARCHAR", "Verified passport, SSN, or tax identifier.", 64, tags=[tag_label("PII.Sensitive"), tag_label("AML_Compliance.FATF_CDD")]),
            col("nationality", "VARCHAR", "ISO-3166 country of citizenship or incorporation.", 8),
            col("kyc_status", "VARCHAR", "KYC lifecycle state: VERIFIED, EDD_REQUIRED, EXPIRED, BLOCKED.", 32),
            col("risk_rating", "VARCHAR", "Assigned AML inherent/residual risk band: HIGH, MEDIUM, LOW.", 16),
            col("is_pep", "BOOLEAN", "True if customer is a Politically Exposed Person or close associate.", tags=[tag_label("AML_Compliance.FATF_CDD")]),
            col("risk_score", "DOUBLE", "Dynamic 0–100 ML composite laundering risk score."),
            col("updated_at", "TIMESTAMP", "Last ontology state synchronization timestamp (UTC)."),
        ],
        extension={"mappedObjectType": "Customer", "syncMode": ["NEAR_REALTIME"], "entityResolutionEnabled": ["YES"]},
        sample_cols=["customer_id", "customer_type", "full_name", "id_number", "nationality", "kyc_status", "risk_rating", "is_pep", "risk_score", "updated_at"],
        sample_rows=[
            ["CUST-1001", "INDIVIDUAL", "Viktor Kovalenko", "CY-P8849201", "CY", "EDD_REQUIRED", "HIGH", True, 94.8, "2026-12-09T11:50:00Z"],
            ["CUST-2001", "CORPORATE", "Meridian Offshore Holdings Ltd", "KY-REG-77412", "KY", "EDD_REQUIRED", "HIGH", False, 91.2, "2026-12-09T11:50:00Z"],
            ["CUST-1002", "INDIVIDUAL", "Daniel Brooks", "US-SSN-***-4412", "US", "VERIFIED", "HIGH", False, 86.5, "2026-12-09T11:50:00Z"],
            ["CUST-1003", "INDIVIDUAL", "Sofia Mendes", "PT-ID-6629104", "PT", "VERIFIED", "HIGH", False, 84.1, "2026-12-09T11:50:00Z"],
            ["CUST-1004", "INDIVIDUAL", "Liam O'Connor", "IE-PP-551902", "IE", "VERIFIED", "HIGH", False, 85.0, "2026-12-09T11:50:00Z"],
            ["CUST-1005", "INDIVIDUAL", "Hannah Chen", "US-SSN-***-8891", "US", "VERIFIED", "LOW", False, 12.4, "2026-12-09T11:50:00Z"],
        ],
        row_count=465200,
    )

    create_table_bundle(
        "aml_ontology_objects", "obj_account", "Object: Bank Account",
        "Canonical Ontology Object table backing `AML_Ontology_Objects.Account`. Tracks account lifecycle, balances, and operational freeze states updated via Ontology Actions.",
        "AML_Compliance.AML_Monitoring", aml_owners,
        [tag_label("DataLayer.Ontology_Object"), tag_label("OntologyRole.ObjectType"), tag_label("Tier.Tier1"),
         gloss_label("AML_Ontology_Objects.Account")],
        [
            col("account_id", "VARCHAR", "Canonical Ontology Object Primary Key for Account.", 64, "PRIMARY_KEY"),
            col("customer_id", "VARCHAR", "Foreign key to owning Customer object (OWNS_ACCOUNT link).", 64),
            col("account_no", "VARCHAR", "Masked IBAN or bank account number.", 64, tags=[tag_label("PII.Sensitive")]),
            col("currency", "VARCHAR", "ISO-4217 account currency.", 8),
            col("status", "VARCHAR", "Operational state: ACTIVE, CREDIT_ONLY, FROZEN, CLOSED.", 32),
            col("open_date", "DATE", "Account opening date."),
            col("branch_code", "VARCHAR", "Domicile branch or digital entity code.", 32),
            col("balance_usd", "DECIMAL", "Current cleared balance normalized in USD."),
        ],
        constraints=[{
            "constraintType": "FOREIGN_KEY",
            "columns": ["customer_id"],
            "referredColumns": [f"{S_OBJ}.obj_customer.customer_id"],
        }],
        extension={"mappedObjectType": "Account", "syncMode": ["REALTIME_CDC"], "entityResolutionEnabled": ["NO"]},
        sample_cols=["account_id", "customer_id", "account_no", "currency", "status", "open_date", "branch_code", "balance_usd"],
        sample_rows=[
            ["ACCT-3001", "CUST-2001", "KY88-MRDN-0009-3001", "USD", "FROZEN", "2026-06-14", "OFFSHORE-KY", 4250.00],
            ["ACCT-2002", "CUST-1002", "US44-MRDN-0001-2002", "USD", "CREDIT_ONLY", "2026-09-02", "NY-DIGITAL", 185.50],
            ["ACCT-2003", "CUST-1003", "US44-MRDN-0001-2003", "USD", "CREDIT_ONLY", "2026-09-03", "NY-DIGITAL", 120.00],
            ["ACCT-2004", "CUST-1004", "US44-MRDN-0001-2004", "USD", "CREDIT_ONLY", "2026-09-03", "NY-DIGITAL", 95.00],
            ["ACCT-2005", "CUST-1005", "US44-MRDN-0001-2005", "USD", "ACTIVE", "2022-03-18", "SF-RETAIL", 54200.00],
        ],
        row_count=712400,
    )

    create_table_bundle(
        "aml_ontology_objects", "obj_counterparty", "Object: External Counterparty",
        "Canonical Ontology Object table backing `AML_Ontology_Objects.Counterparty`. Enriches external payment beneficiaries/originators with FATF jurisdiction risk.",
        "AML_Compliance.AML_Monitoring", aml_owners,
        [tag_label("DataLayer.Ontology_Object"), tag_label("OntologyRole.ObjectType"), tag_label("Tier.Tier2"),
         gloss_label("AML_Ontology_Objects.Counterparty")],
        [
            col("counterparty_id", "VARCHAR", "Canonical Ontology Object Primary Key for External Counterparty.", 64, "PRIMARY_KEY"),
            col("entity_name", "VARCHAR", "Normalized beneficiary/originator legal name.", 256),
            col("bank_swift_bic", "VARCHAR", "Counterparty financial institution SWIFT/BIC code.", 32),
            col("country_code", "VARCHAR", "ISO-3166 alpha-2 domicile country.", 8),
            col("is_high_risk_jurisdiction", "BOOLEAN", "True if domiciled in a FATF grey/black-list or high-secrecy jurisdiction."),
        ],
        extension={"mappedObjectType": "Counterparty", "syncMode": ["NEAR_REALTIME"], "entityResolutionEnabled": ["YES"]},
        sample_cols=["counterparty_id", "entity_name", "bank_swift_bic", "country_code", "is_high_risk_jurisdiction"],
        sample_rows=[
            ["CP-5001", "Apex Maritime Ventures SA", "BCTOPAPA", "PA", True],
            ["CP-5002", "Vanguard Index Fund", "BOFAUS3N", "US", False],
            ["CP-5003", "Nordic Logistics Trading GmbH", "DEUTDEFF", "DE", False],
        ],
        row_count=128900,
    )

    create_table_bundle(
        "aml_ontology_objects", "obj_transaction", "Object: Financial Transaction",
        "Canonical Ontology Object table backing `AML_Ontology_Objects.Transaction`. Unified real-time payment ledger normalized to USD for structuring, velocity, and graph analytics.",
        "AML_Compliance.AML_Monitoring", aml_owners,
        [tag_label("DataLayer.Ontology_Object"), tag_label("OntologyRole.ObjectType"), tag_label("Tier.Tier1"),
         tag_label("AML_Compliance.FinCEN_Reportable"), gloss_label("AML_Ontology_Objects.Transaction")],
        [
            col("txn_id", "VARCHAR", "Canonical Ontology Object Primary Key for Transaction.", 64, "PRIMARY_KEY"),
            col("from_account_id", "VARCHAR", "Originating debit Account (INITIATES_TXN link).", 64),
            col("to_account_id", "VARCHAR", "Destination internal Account if on-us transfer.", 64),
            col("counterparty_id", "VARCHAR", "External Counterparty if off-us wire/ACH (RECEIVES_TXN link).", 64),
            col("amount", "DECIMAL", "Original transaction amount."),
            col("currency", "VARCHAR", "ISO-4217 currency code.", 8),
            col("amount_usd", "DECIMAL", "FX-normalized transaction value in USD.", tags=[tag_label("AML_Compliance.FinCEN_Reportable")]),
            col("channel", "VARCHAR", "Payment rail: CASH, WIRE_SWIFT, ACH, INTERNAL.", 32),
            col("txn_timestamp", "TIMESTAMP", "UTC settlement timestamp."),
            col("country_code", "VARCHAR", "Destination jurisdiction ISO-3166 code.", 8),
        ],
        constraints=[
            {"constraintType": "FOREIGN_KEY", "columns": ["from_account_id"], "referredColumns": [f"{S_OBJ}.obj_account.account_id"]},
            {"constraintType": "FOREIGN_KEY", "columns": ["counterparty_id"], "referredColumns": [f"{S_OBJ}.obj_counterparty.counterparty_id"]},
        ],
        extension={"mappedObjectType": "Transaction", "syncMode": ["REALTIME_CDC"], "entityResolutionEnabled": ["NO"]},
        sample_cols=["txn_id", "from_account_id", "to_account_id", "counterparty_id", "amount", "currency", "amount_usd", "channel", "txn_timestamp", "country_code"],
        sample_rows=[
            ["TXN-88001", "ACCT-2002", "ACCT-3001", None, 9800.00, "USD", 9800.00, "CASH", "2026-12-09T08:12:00Z", "KY"],
            ["TXN-88002", "ACCT-2003", "ACCT-3001", None, 9750.00, "USD", 9750.00, "CASH", "2026-12-09T09:05:00Z", "KY"],
            ["TXN-88003", "ACCT-2004", "ACCT-3001", None, 9900.00, "USD", 9900.00, "CASH", "2026-12-09T10:18:00Z", "KY"],
            ["TXN-88004", "ACCT-3001", None, "CP-5001", 29200.00, "USD", 29200.00, "WIRE_SWIFT", "2026-12-09T11:45:00Z", "PA"],
            ["TXN-88005", "ACCT-2005", None, "CP-5002", 4500.00, "USD", 4500.00, "ACH", "2026-12-09T12:00:00Z", "US"],
        ],
        row_count=18450000,
    )

    create_table_bundle(
        "aml_ontology_objects", "obj_device_network", "Object: Device & Network Fingerprint",
        "Canonical Ontology Object table backing `AML_Ontology_Objects.DeviceAndNetwork`. Tracks device/IP sharing fan-in to surface coordinated mule rings.",
        "AML_Compliance.AML_Monitoring", eng_owners,
        [tag_label("DataLayer.Ontology_Object"), tag_label("OntologyRole.ObjectType"), tag_label("Tier.Tier2"),
         gloss_label("AML_Ontology_Objects.DeviceAndNetwork")],
        [
            col("device_id", "VARCHAR", "Canonical Ontology Object Primary Key for Device.", 64, "PRIMARY_KEY"),
            col("device_fingerprint", "VARCHAR", "Normalized hardware/browser fingerprint token.", 128),
            col("ip_address", "VARCHAR", "Last observed IPv4/IPv6 network address.", 64, tags=[tag_label("PII.Sensitive")]),
            col("geo_country", "VARCHAR", "Resolved GeoIP country ISO code.", 8),
            col("is_vpn_or_tor", "BOOLEAN", "True if IP belongs to a known VPN/Tor anonymizer exit node."),
            col("shared_customer_cnt", "INT", "Count of distinct Customers authenticating from this device within 30 days."),
        ],
        extension={"mappedObjectType": "DeviceAndNetwork", "syncMode": ["NEAR_REALTIME"], "entityResolutionEnabled": ["YES"]},
        sample_cols=["device_id", "device_fingerprint", "ip_address", "geo_country", "is_vpn_or_tor", "shared_customer_cnt"],
        sample_rows=[
            ["DEV-9001", "fp_9a8f7c6e5d4b3a21", "185.220.101.42", "CY", True, 4],
            ["DEV-9002", "fp_1b2c3d4e5f6a7b89", "73.162.44.19", "US", False, 1],
        ],
        row_count=942000,
    )

    create_table_bundle(
        "aml_ontology_objects", "obj_watchlist_entity", "Object: Sanctions & PEP Watchlist Entity",
        "Canonical Ontology Object table backing `AML_Ontology_Objects.WatchlistEntity`. Consolidated authoritative sanctions and PEP records for fuzzy screening.",
        "AML_Compliance.KYC_CDD", aml_owners,
        [tag_label("DataLayer.Ontology_Object"), tag_label("OntologyRole.ObjectType"), tag_label("Tier.Tier1"),
         tag_label("AML_Compliance.Sanctions_Critical"), tag_label("RiskTier.Prohibited"),
         gloss_label("AML_Ontology_Objects.WatchlistEntity")],
        [
            col("watchlist_id", "VARCHAR", "Canonical Ontology Object Primary Key for Watchlist Entry.", 64, "PRIMARY_KEY"),
            col("source_list", "VARCHAR", "Sanctions authority: OFAC_SDN, UN_SC, EU_SANCTIONS, WORLD_CHECK_PEP.", 64),
            col("entity_name", "VARCHAR", "Primary listed name.", 256),
            col("aliases", "VARCHAR", "Known spelling variants and transliterations.", 512),
            col("sanction_program", "VARCHAR", "Statutory sanctions program code.", 64),
            col("effective_date", "TIMESTAMP", "Timestamp when record was added or refreshed in the Ontology."),
        ],
        extension={"mappedObjectType": "WatchlistEntity", "syncMode": ["T_PLUS_1_BATCH"], "entityResolutionEnabled": ["YES"]},
        sample_cols=["watchlist_id", "source_list", "entity_name", "aliases", "sanction_program", "effective_date"],
        sample_rows=[
            ["WL-8001", "OFAC_SDN", "Viktor A. Kovalenko", "V. Kovalenko; Victor Kovalenko", "EO-14024", "2026-12-07T03:00:00Z"],
            ["WL-8002", "UN_SC", "Crimson Shipping Corp", "Crimson Maritime Ltd", "UN-DPRK", "2026-12-07T03:00:00Z"],
            ["WL-8003", "WORLD_CHECK_PEP", "Aleksei Morozov", "Alexey Morozov", "FOREIGN_PEP_TIER1", "2026-12-07T03:00:00Z"],
        ],
        row_count=185400,
    )

    create_table_bundle(
        "aml_ontology_objects", "obj_aml_alert", "Object: AML Monitoring Alert",
        "Canonical Ontology Object table backing `AML_Ontology_Objects.AMLAlert`. Stores real-time rule, graph, and watchlist alerts pending FIU triage.",
        "AML_Compliance.AML_Monitoring", aml_owners,
        [tag_label("DataLayer.Ontology_Object"), tag_label("OntologyRole.ObjectType"), tag_label("Tier.Tier1"),
         tag_label("RiskTier.High_Risk"), gloss_label("AML_Ontology_Objects.AMLAlert")],
        [
            col("alert_id", "VARCHAR", "Canonical Ontology Object Primary Key for AML Alert.", 64, "PRIMARY_KEY"),
            col("customer_id", "VARCHAR", "Subject Customer object under alert.", 64),
            col("rule_code", "VARCHAR", "Triggering monitoring scenario or model code.", 64),
            col("typology", "VARCHAR", "Associated AML typology (Structuring, Rapid_Movement, Mule_Ring, Sanctions_Hit).", 64),
            col("alert_score", "DOUBLE", "Composite alert risk score (0–100) produced by rules + ML triage."),
            col("status", "VARCHAR", "Disposition status: OPEN, ESCALATED_TO_CASE, CLOSED_FALSE_POSITIVE.", 32),
            col("triggered_at", "TIMESTAMP", "UTC timestamp when alert fired."),
        ],
        constraints=[{"constraintType": "FOREIGN_KEY", "columns": ["customer_id"], "referredColumns": [f"{S_OBJ}.obj_customer.customer_id"]}],
        extension={"mappedObjectType": "AMLAlert", "syncMode": ["REALTIME_CDC"], "entityResolutionEnabled": ["NO"]},
        sample_cols=["alert_id", "customer_id", "rule_code", "typology", "alert_score", "status", "triggered_at"],
        sample_rows=[
            ["ALT-7001", "CUST-2001", "RULE-TM-101-STRUCTURING", "Structuring_Smurfing", 92.5, "ESCALATED_TO_CASE", "2026-12-09T10:20:05Z"],
            ["ALT-7002", "CUST-2001", "RULE-TM-204-PASS-THROUGH", "Rapid_Fund_Movement", 88.0, "ESCALATED_TO_CASE", "2026-12-09T11:46:10Z"],
            ["ALT-7003", "CUST-1002", "GNN-MULE-RING-V2", "Mule_Account_Network", 95.2, "ESCALATED_TO_CASE", "2026-12-09T11:47:00Z"],
            ["ALT-7004", "CUST-1001", "WL-OFAC-FUZZY-090", "Shell_Company_Layering", 94.0, "ESCALATED_TO_CASE", "2026-12-09T11:48:30Z"],
            ["ALT-7005", "CUST-1005", "RULE-TM-108-ACH-SPIKE", "Rapid_Fund_Movement", 21.0, "CLOSED_FALSE_POSITIVE", "2026-12-09T12:05:00Z"],
        ],
        row_count=34820,
    )

    create_table_bundle(
        "aml_ontology_objects", "obj_investigation_case", "Object: FIU Investigation Case",
        "Canonical Ontology Object table backing `AML_Ontology_Objects.InvestigationCase`. Aggregates correlated alerts into formal FIU investigation dossiers.",
        "AML_Compliance.AML_Investigation", fiu_owners,
        [tag_label("DataLayer.Ontology_Object"), tag_label("OntologyRole.ObjectType"), tag_label("Tier.Tier1"),
         tag_label("AML_Compliance.STR_Confidential"), gloss_label("AML_Ontology_Objects.InvestigationCase")],
        [
            col("case_id", "VARCHAR", "Canonical Ontology Object Primary Key for Investigation Case.", 64, "PRIMARY_KEY"),
            col("primary_customer_id", "VARCHAR", "Primary subject Customer or Corporate entity under investigation.", 64),
            col("case_title", "VARCHAR", "Human-readable investigation summary title.", 256),
            col("assignee_user", "VARCHAR", "Assigned FIU investigator username.", 64),
            col("priority", "VARCHAR", "Case urgency: CRITICAL, HIGH, MEDIUM, LOW.", 16),
            col("total_suspicious_amount_usd", "DECIMAL", "Total USD volume of correlated suspicious transactions."),
            col("status", "VARCHAR", "Workflow state: OPEN, IN_REVIEW, ESCALATED_TO_SAR, CLOSED_NO_ACTION.", 32),
            col("due_date", "DATE", "Regulatory 30-day investigation SLA deadline."),
        ],
        constraints=[{"constraintType": "FOREIGN_KEY", "columns": ["primary_customer_id"], "referredColumns": [f"{S_OBJ}.obj_customer.customer_id"]}],
        extension={"mappedObjectType": "InvestigationCase", "syncMode": ["REALTIME_CDC"], "entityResolutionEnabled": ["NO"]},
        sample_cols=["case_id", "primary_customer_id", "case_title", "assignee_user", "priority", "total_suspicious_amount_usd", "status", "due_date"],
        sample_rows=[
            ["CASE-2026-0412", "CUST-2001", "Operation Meridian: Smurfing Mule Ring & Offshore PEP Layering", "aml_investigator", "CRITICAL", 294500.00, "ESCALATED_TO_SAR", "2027-01-08"],
            ["CASE-2026-0413", "CUST-1005", "Routine Investment Rebalancing Review", "aml_investigator", "LOW", 4500.00, "CLOSED_NO_ACTION", "2027-01-08"],
        ],
        row_count=4120,
    )

    create_table_bundle(
        "aml_ontology_objects", "obj_str_report", "Object: SAR / STR Regulatory Filing",
        "Canonical Ontology Object table backing `AML_Ontology_Objects.STRReport`. Strictly restricted under anti-tipping-off policy (`AML_Compliance.STR_Confidential`).",
        "AML_Compliance.AML_Investigation", fiu_owners,
        [tag_label("DataLayer.Ontology_Object"), tag_label("OntologyRole.ObjectType"), tag_label("Tier.Tier1"),
         tag_label("AML_Compliance.STR_Confidential"), tag_label("AML_Compliance.FinCEN_Reportable"),
         gloss_label("AML_Ontology_Objects.STRReport")],
        [
            col("str_id", "VARCHAR", "Canonical Ontology Object Primary Key for SAR/STR Filing.", 64, "PRIMARY_KEY"),
            col("case_id", "VARCHAR", "Originating FIU Investigation Case (GENERATES_STR link).", 64),
            col("regulator_ref_no", "VARCHAR", "FinCEN BSA E-Filing confirmation reference number.", 64, tags=[tag_label("AML_Compliance.FinCEN_Reportable")]),
            col("suspicious_activity_codes", "VARCHAR", "FinCEN SAR Part II suspicious activity classification codes.", 256),
            col("report_status", "VARCHAR", "DRAFT, PENDING_OFFICER_APPROVAL, SUBMITTED_TO_FINCEN, ACKNOWLEDGED.", 32),
            col("submitted_at", "TIMESTAMP", "UTC timestamp of regulatory transmission."),
        ],
        constraints=[{"constraintType": "FOREIGN_KEY", "columns": ["case_id"], "referredColumns": [f"{S_OBJ}.obj_investigation_case.case_id"]}],
        extension={"mappedObjectType": "STRReport", "syncMode": ["REALTIME_CDC"], "entityResolutionEnabled": ["NO"]},
        sample_cols=["str_id", "case_id", "regulator_ref_no", "suspicious_activity_codes", "report_status", "submitted_at"],
        sample_rows=[
            ["STR-2026-0089", "CASE-2026-0412", "BSA-ID-310002948172", "STRUCTURING;WIRE_LAYERING;SHELL_COMPANY_UBO;SANCTIONS_ASSOCIATE", "SUBMITTED_TO_FINCEN", "2026-12-09T14:10:00Z"],
        ],
        row_count=918,
    )

    # ------------------------------------------------------------------
    # 5.4 Schema 3: aml_ontology_links (5 Relationship Bridge Tables)
    # ------------------------------------------------------------------
    link_common = [tag_label("DataLayer.Ontology_Link"), tag_label("OntologyRole.LinkType"), tag_label("Tier.Tier1")]

    create_table_bundle(
        "aml_ontology_links", "link_beneficial_ownership", "Link: Beneficial Ownership (UBO)",
        "Graph edge table backing `AML_Ontology_Links.BENEFICIAL_OWNER_OF`. Resolves multi-tier corporate equity and effective control back to natural persons.",
        "AML_Compliance.KYC_CDD", aml_owners,
        link_common + [tag_label("AML_Compliance.FATF_CDD"), gloss_label("AML_Ontology_Links.BENEFICIAL_OWNER_OF")],
        [
            col("ubo_customer_id", "VARCHAR", "Natural-person Ultimate Beneficial Owner Customer ID.", 64),
            col("corp_customer_id", "VARCHAR", "Controlled Corporate Customer ID.", 64),
            col("ownership_pct", "DECIMAL", "Effective aggregate ownership percentage (0–100)."),
            col("layer_depth", "INT", "Number of intermediate holding/shell company hops."),
            col("is_actual_controller", "BOOLEAN", "True if natural person exercises ≥25% ownership or effective control."),
        ],
        constraints=[
            {"constraintType": "FOREIGN_KEY", "columns": ["ubo_customer_id"], "referredColumns": [f"{S_OBJ}.obj_customer.customer_id"]},
            {"constraintType": "FOREIGN_KEY", "columns": ["corp_customer_id"], "referredColumns": [f"{S_OBJ}.obj_customer.customer_id"]},
        ],
        extension={"mappedObjectType": "BENEFICIAL_OWNER_OF", "syncMode": ["T_PLUS_1_BATCH"], "entityResolutionEnabled": ["YES"]},
        sample_cols=["ubo_customer_id", "corp_customer_id", "ownership_pct", "layer_depth", "is_actual_controller"],
        sample_rows=[
            ["CUST-1001", "CUST-2001", 85.00, 3, True],
        ],
        row_count=62400,
    )

    create_table_bundle(
        "aml_ontology_links", "link_customer_device", "Link: Customer <-> Device Sharing",
        "Graph edge table backing `AML_Ontology_Links.USES_DEVICE`. Connects Customers to digital devices/IPs for mule-ring cluster detection.",
        "AML_Compliance.AML_Monitoring", eng_owners,
        link_common + [gloss_label("AML_Ontology_Links.USES_DEVICE")],
        [
            col("customer_id", "VARCHAR", "Customer Object ID.", 64),
            col("device_id", "VARCHAR", "DeviceAndNetwork Object ID.", 64),
            col("first_seen_at", "TIMESTAMP", "First authentication timestamp on this device."),
            col("last_seen_at", "TIMESTAMP", "Most recent authentication timestamp."),
            col("login_cnt_30d", "INT", "Number of logins in rolling 30-day window."),
        ],
        constraints=[
            {"constraintType": "FOREIGN_KEY", "columns": ["customer_id"], "referredColumns": [f"{S_OBJ}.obj_customer.customer_id"]},
            {"constraintType": "FOREIGN_KEY", "columns": ["device_id"], "referredColumns": [f"{S_OBJ}.obj_device_network.device_id"]},
        ],
        extension={"mappedObjectType": "USES_DEVICE", "syncMode": ["NEAR_REALTIME"], "entityResolutionEnabled": ["NO"]},
        sample_cols=["customer_id", "device_id", "first_seen_at", "last_seen_at", "login_cnt_30d"],
        sample_rows=[
            ["CUST-1001", "DEV-9001", "2026-11-12T06:00:00Z", "2026-12-09T07:55:00Z", 18],
            ["CUST-1002", "DEV-9001", "2026-11-28T08:00:00Z", "2026-12-09T08:05:11Z", 14],
            ["CUST-1003", "DEV-9001", "2026-11-29T09:10:00Z", "2026-12-09T08:58:02Z", 12],
            ["CUST-1004", "DEV-9001", "2026-12-01T10:00:00Z", "2026-12-09T10:11:47Z", 9],
            ["CUST-1005", "DEV-9002", "2025-01-10T14:00:00Z", "2026-12-09T11:55:00Z", 42],
        ],
        row_count=1680000,
    )

    create_table_bundle(
        "aml_ontology_links", "link_entity_watchlist_hit", "Link: Customer -> Watchlist Match",
        "Graph edge table backing `AML_Ontology_Links.MATCHES_WATCHLIST`. Records fuzzy/phonetic sanctions and PEP screening hits.",
        "AML_Compliance.KYC_CDD", aml_owners,
        link_common + [tag_label("AML_Compliance.Sanctions_Critical"), gloss_label("AML_Ontology_Links.MATCHES_WATCHLIST")],
        [
            col("customer_id", "VARCHAR", "Matched Customer Object ID.", 64),
            col("watchlist_id", "VARCHAR", "Matched WatchlistEntity Object ID.", 64),
            col("match_score", "DOUBLE", "Fuzzy name/DOB similarity score (0.0–1.0)."),
            col("match_method", "VARCHAR", "Algorithm: JARO_WINKLER, SOUNDEX_EXACT, EMBEDDING_COSINE.", 64),
            col("review_status", "VARCHAR", "PENDING_REVIEW, CONFIRMED_TRUE_MATCH, FALSE_POSITIVE.", 32),
        ],
        constraints=[
            {"constraintType": "FOREIGN_KEY", "columns": ["customer_id"], "referredColumns": [f"{S_OBJ}.obj_customer.customer_id"]},
            {"constraintType": "FOREIGN_KEY", "columns": ["watchlist_id"], "referredColumns": [f"{S_OBJ}.obj_watchlist_entity.watchlist_id"]},
        ],
        extension={"mappedObjectType": "MATCHES_WATCHLIST", "syncMode": ["NEAR_REALTIME"], "entityResolutionEnabled": ["YES"]},
        sample_cols=["customer_id", "watchlist_id", "match_score", "match_method", "review_status"],
        sample_rows=[
            ["CUST-1001", "WL-8001", 0.94, "JARO_WINKLER", "CONFIRMED_TRUE_MATCH"],
        ],
        row_count=1285,
    )

    create_table_bundle(
        "aml_ontology_links", "link_alert_transaction", "Link: Alert <-> Evidence Transactions",
        "Graph edge table backing `AML_Ontology_Links.TRIGGERS_ALERT`. Links each AML Alert to the exact supporting Transaction objects.",
        "AML_Compliance.AML_Monitoring", aml_owners,
        link_common + [gloss_label("AML_Ontology_Links.TRIGGERS_ALERT")],
        [
            col("alert_id", "VARCHAR", "Triggered AMLAlert Object ID.", 64),
            col("txn_id", "VARCHAR", "Supporting Transaction Object ID.", 64),
            col("role_in_pattern", "VARCHAR", "Pattern role: STRUCTURED_LEG, RAPID_OUTFLOW, MULE_FUNNEL.", 64),
        ],
        constraints=[
            {"constraintType": "FOREIGN_KEY", "columns": ["alert_id"], "referredColumns": [f"{S_OBJ}.obj_aml_alert.alert_id"]},
            {"constraintType": "FOREIGN_KEY", "columns": ["txn_id"], "referredColumns": [f"{S_OBJ}.obj_transaction.txn_id"]},
        ],
        extension={"mappedObjectType": "TRIGGERS_ALERT", "syncMode": ["REALTIME_CDC"], "entityResolutionEnabled": ["NO"]},
        sample_cols=["alert_id", "txn_id", "role_in_pattern"],
        sample_rows=[
            ["ALT-7001", "TXN-88001", "STRUCTURED_LEG"],
            ["ALT-7001", "TXN-88002", "STRUCTURED_LEG"],
            ["ALT-7001", "TXN-88003", "STRUCTURED_LEG"],
            ["ALT-7002", "TXN-88004", "RAPID_OUTFLOW"],
            ["ALT-7005", "TXN-88005", "BASELINE_ACH"],
        ],
        row_count=98400,
    )

    create_table_bundle(
        "aml_ontology_links", "link_case_alert", "Link: Investigation Case <-> Correlated Alerts",
        "Graph edge table backing `AML_Ontology_Links.AGGREGATED_INTO_CASE`. Maps multiple AML Alerts into unified FIU Investigation Cases.",
        "AML_Compliance.AML_Investigation", fiu_owners,
        link_common + [tag_label("AML_Compliance.STR_Confidential"), gloss_label("AML_Ontology_Links.AGGREGATED_INTO_CASE")],
        [
            col("case_id", "VARCHAR", "Parent InvestigationCase Object ID.", 64),
            col("alert_id", "VARCHAR", "Aggregated AMLAlert Object ID.", 64),
            col("linked_at", "TIMESTAMP", "UTC timestamp when alert was consolidated into the case."),
        ],
        constraints=[
            {"constraintType": "FOREIGN_KEY", "columns": ["case_id"], "referredColumns": [f"{S_OBJ}.obj_investigation_case.case_id"]},
            {"constraintType": "FOREIGN_KEY", "columns": ["alert_id"], "referredColumns": [f"{S_OBJ}.obj_aml_alert.alert_id"]},
        ],
        extension={"mappedObjectType": "AGGREGATED_INTO_CASE", "syncMode": ["REALTIME_CDC"], "entityResolutionEnabled": ["NO"]},
        sample_cols=["case_id", "alert_id", "linked_at"],
        sample_rows=[
            ["CASE-2026-0412", "ALT-7001", "2026-12-09T11:55:00Z"],
            ["CASE-2026-0412", "ALT-7002", "2026-12-09T11:55:00Z"],
            ["CASE-2026-0412", "ALT-7003", "2026-12-09T11:55:00Z"],
            ["CASE-2026-0412", "ALT-7004", "2026-12-09T11:55:00Z"],
            ["CASE-2026-0413", "ALT-7005", "2026-12-09T12:15:00Z"],
        ],
        row_count=19650,
    )

    # 5.5 Kafka Topics (Real-Time Event Layer)
    topics = [
        ("topic_core_txn_realtime", "Core Banking Real-Time Transactions Stream", "AML_Compliance.AML_Monitoring",
         "High-throughput Kafka topic emitting normalized payment events within 50ms of core ledger settlement.",
         [
             {"name": "txn_id", "dataType": "STRING", "description": "Transaction identifier"},
             {"name": "from_account_id", "dataType": "STRING", "description": "Originating account"},
             {"name": "amount_usd", "dataType": "DOUBLE", "description": "Normalized USD value"},
             {"name": "channel", "dataType": "STRING", "description": "Payment rail"},
             {"name": "txn_timestamp", "dataType": "STRING", "description": "ISO-8601 UTC event time"},
         ],
         [json.dumps({"txn_id": "TXN-88001", "from_account_id": "ACCT-2002", "amount_usd": 9800.0, "channel": "CASH", "txn_timestamp": "2026-12-09T08:12:00Z"})]),
        ("topic_aml_alert_events", "AML Real-Time Alert Trigger Stream", "AML_Compliance.AML_Monitoring",
         "Event stream published by the Flink transaction monitoring engine whenever a rule or ML model fires an AML Alert.",
         [
             {"name": "alert_id", "dataType": "STRING", "description": "Generated alert ID"},
             {"name": "customer_id", "dataType": "STRING", "description": "Subject customer"},
             {"name": "typology", "dataType": "STRING", "description": "Triggered AML typology"},
             {"name": "alert_score", "dataType": "DOUBLE", "description": "Composite risk score"},
         ],
         [json.dumps({"alert_id": "ALT-7001", "customer_id": "CUST-2001", "typology": "Structuring_Smurfing", "alert_score": 92.5})]),
        ("topic_account_action_audit", "Ontology Action Execution Audit Stream", "AML_Compliance.AML_Investigation",
         "Immutable compliance audit topic recording every Ontology Action write-back (account freeze, EDD trigger, SAR filing) with actor identity.",
         [
             {"name": "action_id", "dataType": "STRING", "description": "Action execution UUID"},
             {"name": "action_name", "dataType": "STRING", "description": "Invoked Ontology Action endpoint"},
             {"name": "target_object_id", "dataType": "STRING", "description": "Mutated object primary key"},
             {"name": "actor_user", "dataType": "STRING", "description": "Approving compliance officer"},
         ],
         [json.dumps({"action_id": "ACT-9901", "action_name": "freeze_account", "target_object_id": "ACCT-3001", "actor_user": "aml_officer"})]),
    ]

    for t_name, t_display, dom, desc, fields, sample_msgs in topics:
        res = om.safe_put(f"Topic {t_name}", "/topics", {
            "name": t_name,
            "displayName": t_display,
            "description": desc,
            "service": "aml_kafka_cluster",
            "partitions": 12,
            "replicationFactor": 3,
            "owners": eng_owners,
            "domains": [dom],
            "tags": [tag_label("OntologyRole.BackingDataset")],
            "messageSchema": {
                "schemaType": "JSON",
                "schemaFields": fields,
            },
        })
        if res and res.get("id"):
            om.safe_put(f"TopicSampleData {t_name}", f"/topics/{res['id']}/sampleData", {
                "messages": sample_msgs,
            })

    return created_tables


# ---------------------------------------------------------------------------
# MODULE 6: Kinetic Layer — Pipelines, ML Models, Action APIs & Dashboards
# ---------------------------------------------------------------------------


def seed_module_6_kinetic_layer(om: OpenMetadataClient, refs: Dict[str, Any], has_cp: bool) -> None:
    print("\n=== MODULE 6: Kinetic Layer (Pipelines, ML Models, Action APIs & Dashboards) ===")
    eng_owners = [{"id": refs["teams"]["Data_Engineering_Team"]["id"], "type": "team"}] if "Data_Engineering_Team" in refs["teams"] else []
    ml_owners = [{"id": refs["teams"]["Risk_Modeling_Team"]["id"], "type": "team"}] if "Risk_Modeling_Team" in refs["teams"] else eng_owners
    aml_owners = [{"id": refs["teams"]["AML_Compliance_Group"]["id"], "type": "team"}] if "AML_Compliance_Group" in refs["teams"] else []
    fiu_owners = [{"id": refs["teams"]["FIU_Investigation_Team"]["id"], "type": "team"}] if "FIU_Investigation_Team" in refs["teams"] else []

    S_OBJ = "bank_data_platform.enterprise_aml_dw.aml_ontology_objects"
    S_LNK = "bank_data_platform.enterprise_aml_dw.aml_ontology_links"

    # 6.1 Pipelines (4 core processing pipelines)
    pipelines = [
        ("pl_entity_resolution_customer", "Customer & UBO Entity Resolution Pipeline", "AML_Compliance.KYC_CDD", "0 */4 * * *",
         "Deduplicates Core Banking CIF records into canonical `obj_customer` objects and resolves multi-hop corporate shareholding chains into `link_beneficial_ownership`.",
         [
             {"name": "ingest_cif_cdc", "displayName": "Ingest CIF CDC Delta", "taskType": "SparkOperator"},
             {"name": "probabilistic_er_match", "displayName": "Probabilistic Entity Resolution", "taskType": "SparkOperator", "downstreamTasks": ["resolve_ubo_graph"]},
             {"name": "resolve_ubo_graph", "displayName": "Resolve Multi-Hop UBO Ownership", "taskType": "GraphOperator"},
         ]),
        ("pl_flink_realtime_txn_monitoring", "Flink Real-Time Transaction Monitoring Engine", "AML_Compliance.AML_Monitoring", "* * * * *",
         "Stateful Apache Flink streaming job consuming `topic_core_txn_realtime`, hydrating `obj_transaction`, and evaluating Structuring ($10k threshold) & Rapid Fund Movement rules to emit `obj_aml_alert`.",
         [
             {"name": "consume_kafka_txn", "displayName": "Consume Real-Time Payment Stream", "taskType": "FlinkSource"},
             {"name": "fx_normalize_usd", "displayName": "Normalize FX to USD", "taskType": "FlinkTransform"},
             {"name": "eval_structuring_window", "displayName": "Evaluate 24h Structuring & Velocity Windows", "taskType": "FlinkCEP"},
             {"name": "emit_aml_alerts", "displayName": "Publish AML Alerts & Evidence Links", "taskType": "FlinkSink"},
         ]),
        ("pl_watchlist_fuzzy_screening", "OFAC & PEP Fuzzy Watchlist Screening Pipeline", "AML_Compliance.KYC_CDD", "0 4 * * *",
         "Screens canonical Customers and External Counterparties against `obj_watchlist_entity` using Jaro-Winkler and phonetic matching, materializing `link_entity_watchlist_hit`.",
         [
             {"name": "sync_ofac_un_lists", "displayName": "Sync OFAC/UN/PEP Watchlists", "taskType": "PythonOperator"},
             {"name": "run_fuzzy_name_matcher", "displayName": "Execute Fuzzy & Transliteration Matching", "taskType": "SparkOperator"},
         ]),
        ("pl_aml_graph_feature_pipeline", "AML Network Graph Feature & Case Consolidation Pipeline", "AML_Compliance.AML_Monitoring", "*/15 * * * *",
         "Computes shared-device fan-in (`obj_device_network`, `link_customer_device`), 3-hop fund-flow cycles, and consolidates correlated alerts into `obj_investigation_case`.",
         [
             {"name": "build_device_bipartite_graph", "displayName": "Build Customer-Device Bipartite Graph", "taskType": "GraphOperator"},
             {"name": "score_gnn_mule_clusters", "displayName": "Invoke GNN Mule Cluster Scorer", "taskType": "PythonOperator"},
             {"name": "consolidate_case_dossiers", "displayName": "Auto-Aggregate Correlated Alerts to FIU Cases", "taskType": "PythonOperator"},
         ]),
    ]

    for p_name, p_display, dom, cron, desc, tasks in pipelines:
        res = om.safe_put(f"Pipeline {p_name}", "/pipelines", {
            "name": p_name,
            "displayName": p_display,
            "description": desc,
            "service": "aml_orchestrator",
            "scheduleInterval": cron,
            "tasks": tasks,
            "owners": eng_owners,
            "domains": [dom],
            "tags": [tag_label("OntologyRole.RuleOrLogic")],
        })
        if res and res.get("fullyQualifiedName"):
            encoded_fqn = urllib.parse.quote(res["fullyQualifiedName"], safe="")
            om.safe_put(f"PipelineStatus {p_name}", f"/pipelines/{encoded_fqn}/status", {
                "timestamp": now_ms(-0.5),
                "executionStatus": "Successful",
                "taskStatus": [{"name": t["name"], "executionStatus": "Successful", "startTime": now_ms(-0.6), "endTime": now_ms(-0.5)} for t in tasks],
            })

    # 6.2 ML Models (3 financial crime predictive models with feature lineage to table columns)
    ml_models = [
        ("model_customer_dynamic_risk_score", "Dynamic Customer AML Risk Scoring Model (v2.4)",
         "Gradient-boosted ensemble calculating real-time 0–100 composite money laundering risk score for every `Customer` Ontology object.",
         "XGBoost", "risk_score",
         [
             {"name": "pep_status_flag", "dataType": "categorical", "description": "Politically Exposed Person indicator",
              "featureSources": [{"name": "is_pep", "dataType": "boolean", "dataSource": {"id": "", "type": "table", "fullyQualifiedName": f"{S_OBJ}.obj_customer"}}]},
             {"name": "rolling_7d_txn_volume_usd", "dataType": "numerical", "description": "7-day cumulative outbound USD volume",
              "featureSources": [{"name": "amount_usd", "dataType": "number", "dataSource": {"id": "", "type": "table", "fullyQualifiedName": f"{S_OBJ}.obj_transaction"}}]},
             {"name": "ubo_shell_layer_depth", "dataType": "numerical", "description": "Corporate ownership nesting hops",
              "featureSources": [{"name": "layer_depth", "dataType": "integer", "dataSource": {"id": "", "type": "table", "fullyQualifiedName": f"{S_LNK}.link_beneficial_ownership"}}]},
             {"name": "shared_device_fan_in", "dataType": "numerical", "description": "Distinct customers sharing device fingerprint",
              "featureSources": [{"name": "shared_customer_cnt", "dataType": "integer", "dataSource": {"id": "", "type": "table", "fullyQualifiedName": f"{S_OBJ}.obj_device_network"}}]},
         ],
         [{"name": "max_depth", "value": "6"}, {"name": "learning_rate", "value": "0.05"}, {"name": "auc_roc_validation", "value": "0.962"}]),
        ("model_gnn_mule_account_detector", "GraphSAGE Mule Account Ring Detector (v1.8)",
         "Inductive Graph Neural Network operating over Customer-Account-Device-Transaction Ontology links to detect coordinated money-mule rings.",
         "GraphSAGE (PyTorch Geometric)", "is_mule_ring_member",
         [
             {"name": "device_sharing_degree", "dataType": "numerical", "description": "Bipartite customer-device node degree",
              "featureSources": [{"name": "shared_customer_cnt", "dataType": "integer", "dataSource": {"id": "", "type": "table", "fullyQualifiedName": f"{S_OBJ}.obj_device_network"}}]},
             {"name": "counterparty_jurisdiction_risk", "dataType": "categorical", "description": "Offshore/high-risk destination indicator",
              "featureSources": [{"name": "is_high_risk_jurisdiction", "dataType": "boolean", "dataSource": {"id": "", "type": "table", "fullyQualifiedName": f"{S_OBJ}.obj_counterparty"}}]},
         ],
         [{"name": "num_hops", "value": "3"}, {"name": "embedding_dim", "value": "128"}, {"name": "precision_at_k", "value": "0.914"}]),
        ("model_alert_false_positive_triage", "AML Alert Intelligent Triage & Suppression Model",
         "Supervised classifier ranking Level-1 AML alerts by probability of SAR conversion to reduce investigator false-positive workload by 48%.",
         "LightGBM", "sar_conversion_probability",
         [
             {"name": "raw_rule_alert_score", "dataType": "numerical", "description": "Initial deterministic rule score",
              "featureSources": [{"name": "alert_score", "dataType": "number", "dataSource": {"id": "", "type": "table", "fullyQualifiedName": f"{S_OBJ}.obj_aml_alert"}}]},
             {"name": "watchlist_similarity", "dataType": "numerical", "description": "Max OFAC/PEP fuzzy similarity score",
              "featureSources": [{"name": "match_score", "dataType": "number", "dataSource": {"id": "", "type": "table", "fullyQualifiedName": f"{S_LNK}.link_entity_watchlist_hit"}}]},
         ],
         [{"name": "num_leaves", "value": "31"}, {"name": "false_negative_guardrail", "value": "<0.1%"}]),
    ]

    # Hydrate real table UUIDs for ML featureSources
    table_id_cache: Dict[str, str] = {}
    for fq in [
        f"{S_OBJ}.obj_customer", f"{S_OBJ}.obj_transaction", f"{S_LNK}.link_beneficial_ownership",
        f"{S_OBJ}.obj_device_network", f"{S_OBJ}.obj_counterparty", f"{S_OBJ}.obj_aml_alert",
        f"{S_LNK}.link_entity_watchlist_hit",
    ]:
        t = om.get_by_name("/tables", fq)
        if t and t.get("id"):
            table_id_cache[fq] = t["id"]

    for m_name, m_display, desc, algo, target, features, hparams in ml_models:
        hydrated_features = []
        for f in features:
            f_copy = dict(f)
            srcs = []
            for s in f.get("featureSources", []):
                s_copy = dict(s)
                ds = dict(s["dataSource"])
                tid = table_id_cache.get(ds["fullyQualifiedName"])
                if tid:
                    ds["id"] = tid
                    s_copy["dataSource"] = ds
                    srcs.append(s_copy)
            f_copy["featureSources"] = srcs
            hydrated_features.append(f_copy)

        om.safe_put(f"MLModel {m_name}", "/mlmodels", {
            "name": m_name,
            "displayName": m_display,
            "description": desc,
            "service": "aml_ml_platform",
            "algorithm": algo,
            "target": target,
            "mlFeatures": hydrated_features,
            "mlHyperParameters": hparams,
            "owners": ml_owners,
            "domains": ["AML_Compliance.AML_Monitoring"],
            "tags": [tag_label("OntologyRole.RuleOrLogic"), tag_label("Tier.Tier1")],
        })

    # 6.3 API Collection & 5 Ontology Action Endpoints
    om.safe_put("APICollection AML_Action_Endpoints", "/apiCollections", {
        "name": "AML_Action_Endpoints",
        "displayName": "AML Operational Ontology Actions",
        "description": "Governed write-back REST Action endpoints enabling investigators and automated workflows to mutate live banking objects (Account freeze, EDD workflow, Case escalation, FinCEN SAR filing).",
        "service": "aml_ontology_actions_api",
        "endpointURL": "https://actions-api.internal.meridianbank.demo/v1/actions",
        "owners": aml_owners,
        "domains": ["AML_Compliance.AML_Investigation"],
        "tags": [tag_label("OntologyRole.ActionType")],
    })

    action_endpoints = [
        ("action_freeze_account", "Action: Freeze / Restrict Bank Account",
         "Places an immediate `FROZEN` or `CREDIT_ONLY` debit hold on a target `Account` object in Core Banking and emits an immutable compliance audit event. Requires dual-control approval by Chief AML Officer.",
         "https://actions-api.internal.meridianbank.demo/v1/actions/accounts/freeze",
         "Account", "HIGH_APPROVAL_REQUIRED",
         [tag_label("OntologyRole.ActionType"), tag_label("RiskTier.High_Risk")],
         [
             {"name": "account_id", "dataType": "STRING", "description": "Target Account Object Primary Key"},
             {"name": "restriction_mode", "dataType": "STRING", "description": "FROZEN or CREDIT_ONLY"},
             {"name": "case_id", "dataType": "STRING", "description": "Justifying FIU Investigation Case ID"},
             {"name": "approver_id", "dataType": "STRING", "description": "Dual-control Compliance Officer user ID"},
         ],
         [
             {"name": "audit_event_id", "dataType": "STRING", "description": "Immutable action audit UUID"},
             {"name": "new_account_status", "dataType": "STRING", "description": "Confirmed updated Account status"},
         ]),
        ("action_trigger_customer_edd", "Action: Initiate Enhanced Due Diligence (EDD)",
         "Transitions a `Customer` object to `EDD_REQUIRED`, dispatches a source-of-wealth documentation request, and schedules a 14-day compliance review task.",
         "https://actions-api.internal.meridianbank.demo/v1/actions/customers/trigger-edd",
         "Customer", "MEDIUM",
         [tag_label("OntologyRole.ActionType"), tag_label("AML_Compliance.FATF_CDD")],
         [
             {"name": "customer_id", "dataType": "STRING", "description": "Target Customer Object Primary Key"},
             {"name": "trigger_reason", "dataType": "STRING", "description": "PEP_MATCH, UBO_COMPLEXITY, or HIGH_RISK_FLOW"},
             {"name": "due_days", "dataType": "INT", "description": "SLA window in calendar days (default 14)"},
         ],
         [
             {"name": "edd_workflow_id", "dataType": "STRING", "description": "Created KYC EDD workflow ID"},
             {"name": "kyc_status", "dataType": "STRING", "description": "Updated status: EDD_REQUIRED"},
         ]),
        ("action_dismiss_alert", "Action: Dismiss Alert as False Positive",
         "Closes an `AMLAlert` object as `CLOSED_FALSE_POSITIVE` with mandatory investigator rationale fed back into ML triage training datasets.",
         "https://actions-api.internal.meridianbank.demo/v1/actions/alerts/dismiss",
         "AMLAlert", "LOW",
         [tag_label("OntologyRole.ActionType")],
         [
             {"name": "alert_id", "dataType": "STRING", "description": "Target AMLAlert Object Primary Key"},
             {"name": "rationale_code", "dataType": "STRING", "description": "Standardized dismissal taxonomy code"},
             {"name": "investigator_notes", "dataType": "STRING", "description": "Mandatory free-text audit justification"},
         ],
         [
             {"name": "alert_id", "dataType": "STRING", "description": "Updated alert ID"},
             {"name": "status", "dataType": "STRING", "description": "CLOSED_FALSE_POSITIVE"},
         ]),
        ("action_create_case_from_alerts", "Action: Escalate Alerts to Investigation Case",
         "Aggregates one or more correlated `AMLAlert` objects into a new `InvestigationCase` dossier, populates `link_case_alert`, and assigns an FIU investigator.",
         "https://actions-api.internal.meridianbank.demo/v1/actions/cases/create-from-alerts",
         "InvestigationCase", "MEDIUM",
         [tag_label("OntologyRole.ActionType"), tag_label("AML_Compliance.STR_Confidential")],
         [
             {"name": "alert_ids", "dataType": "ARRAY", "description": "List of correlated AMLAlert IDs to consolidate"},
             {"name": "primary_customer_id", "dataType": "STRING", "description": "Lead subject Customer Object ID"},
             {"name": "priority", "dataType": "STRING", "description": "CRITICAL, HIGH, MEDIUM, or LOW"},
         ],
         [
             {"name": "case_id", "dataType": "STRING", "description": "Newly created InvestigationCase Primary Key"},
             {"name": "sla_due_date", "dataType": "STRING", "description": "30-day statutory deadline"},
         ]),
        ("action_submit_str_filing", "Action: Generate & Submit FinCEN SAR/STR Filing",
         "Compiles the statutory FinCEN SAR XML package from an escalated `InvestigationCase`, writes an `STRReport` object, and transmits to the regulatory gateway. Strictly restricted to Chief AML Officer.",
         "https://actions-api.internal.meridianbank.demo/v1/actions/str/submit",
         "STRReport", "HIGH_APPROVAL_REQUIRED",
         [tag_label("OntologyRole.ActionType"), tag_label("AML_Compliance.STR_Confidential"),
          tag_label("AML_Compliance.FinCEN_Reportable")],
         [
             {"name": "case_id", "dataType": "STRING", "description": "Escalated InvestigationCase Primary Key"},
             {"name": "suspicious_activity_codes", "dataType": "ARRAY", "description": "FinCEN Part II activity codes"},
             {"name": "narrative_summary", "dataType": "STRING", "description": "Formal five-Ws FIU investigative narrative"},
         ],
         [
             {"name": "str_id", "dataType": "STRING", "description": "Created STRReport Object Primary Key"},
             {"name": "regulator_ref_no", "dataType": "STRING", "description": "FinCEN BSA E-Filing confirmation number"},
         ]),
    ]

    for ep_name, ep_display, desc, url, tgt_obj, risk_lvl, tags, req_fields, resp_fields in action_endpoints:
        payload: Dict[str, Any] = {
            "name": ep_name,
            "displayName": ep_display,
            "description": desc,
            "apiCollection": "aml_ontology_actions_api.AML_Action_Endpoints",
            "endpointURL": url,
            "requestMethod": "POST",
            "requestSchema": {"schemaType": "JSON", "schemaFields": req_fields},
            "responseSchema": {"schemaType": "JSON", "schemaFields": resp_fields},
            "owners": aml_owners,
            "domains": ["AML_Compliance.AML_Investigation"],
            "tags": tags,
        }
        if has_cp:
            payload["extension"] = {"targetObjectType": tgt_obj, "actionRiskLevel": [risk_lvl]}
        res = om.safe_put(f"APIEndpoint {ep_name}", "/apiEndpoints", payload)
        if res is None and has_cp:
            payload["extension"]["actionRiskLevel"] = risk_lvl
            om.safe_put(f"APIEndpoint {ep_name} (retry)", "/apiEndpoints", payload)

    # 6.4 Charts & Dashboards (3 operational workbench dashboards)
    charts = [
        ("chart_alert_volume_by_typology", "Alert Volume by AML Typology", "Bar",
         "Daily breakdown of open and escalated alerts across Structuring, Rapid Movement, Mule Rings, and Sanctions Hits."),
        ("chart_false_positive_trend", "ML Triage False-Positive Reduction Trend", "Line",
         "Monthly trend comparing alert false-positive rates before and after LightGBM triage deployment."),
        ("chart_fund_flow_network", "Suspicious Fund-Flow & UBO Link Graph", "Other",
         "Interactive multi-hop network graph traversing Customer -> Account -> Transaction -> Counterparty and Shared Devices."),
        ("chart_sar_sla_compliance", "FinCEN 30-Day SAR Filing SLA Tracker", "Area",
         "Percentage of escalated cases filed with FinCEN within the statutory 30-calendar-day window."),
    ]
    for c_name, c_display, c_type, c_desc in charts:
        om.safe_put(f"Chart {c_name}", "/charts", {
            "name": c_name,
            "displayName": c_display,
            "description": c_desc,
            "chartType": c_type,
            "service": "aml_workbench_bi",
            "owners": fiu_owners,
            "domains": ["AML_Compliance.AML_Investigation"],
        })

    dashboards = [
        ("dash_aml_executive_overview", "AML Executive Command & Alert Triage Dashboard",
         "Executive monitoring dashboard tracking alert queues, typology spikes, false-positive suppression, and high-risk customer exposure.",
         ["aml_workbench_bi.chart_alert_volume_by_typology", "aml_workbench_bi.chart_false_positive_trend"],
         [tag_label("DataLayer.ADS_App"), tag_label("Tier.Tier1")]),
        ("dash_case_investigation_graph", "FIU Link Analysis & Fund-Flow Investigation Workbench",
         "Interactive Ontology investigation workbench visualizing UBO corporate layers, shared-device mule rings, and structured wire flows.",
         ["aml_workbench_bi.chart_fund_flow_network"],
         [tag_label("DataLayer.ADS_App"), tag_label("AML_Compliance.STR_Confidential"), tag_label("Tier.Tier1")]),
        ("dash_regulatory_str_sla", "Regulatory SAR/STR Filing & Audit SLA Dashboard",
         "Compliance officer governance board monitoring FinCEN 30-day filing SLAs, open critical cases, and watchlist freshness health.",
         ["aml_workbench_bi.chart_sar_sla_compliance"],
         [tag_label("DataLayer.ADS_App"), tag_label("AML_Compliance.STR_Confidential"), tag_label("AML_Compliance.FinCEN_Reportable")]),
    ]
    for d_name, d_display, d_desc, d_charts, d_tags in dashboards:
        om.safe_put(f"Dashboard {d_name}", "/dashboards", {
            "name": d_name,
            "displayName": d_display,
            "description": d_desc,
            "service": "aml_workbench_bi",
            "charts": d_charts,
            "owners": fiu_owners,
            "domains": ["AML_Compliance.AML_Investigation"],
            "tags": d_tags,
        })


# ---------------------------------------------------------------------------
# MODULE 7: Data Products & End-to-End Table + Column Lineage
# ---------------------------------------------------------------------------


def seed_module_7_products_and_lineage(om: OpenMetadataClient, refs: Dict[str, Any]) -> None:
    print("\n=== MODULE 7: Data Products & End-to-End Table/Column Lineage ===")
    aml_owners = [{"id": refs["teams"]["AML_Compliance_Group"]["id"], "type": "team"}] if "AML_Compliance_Group" in refs["teams"] else []
    fiu_owners = [{"id": refs["teams"]["FIU_Investigation_Team"]["id"], "type": "team"}] if "FIU_Investigation_Team" in refs["teams"] else []

    S_ODS = "bank_data_platform.enterprise_aml_dw.ods_core_banking"
    S_OBJ = "bank_data_platform.enterprise_aml_dw.aml_ontology_objects"
    S_LNK = "bank_data_platform.enterprise_aml_dw.aml_ontology_links"

    # Helper to resolve entity IDs for lineage and data products
    def resolve_ref(etype: str, endpoint: str, fqn: str) -> Optional[Dict[str, str]]:
        obj = om.get_by_name(endpoint, fqn)
        if obj and obj.get("id"):
            return {"id": obj["id"], "type": etype}
        return None

    # 7.1 Data Products
    data_products = [
        ("DP_AML_Ontology_Core", "AML Operational Ontology Core Dataset", "AML_Compliance", aml_owners,
         "Enterprise-certified collection of all 9 canonical Object tables and 5 Link tables forming the Banking AML Operational Ontology.",
         [
             ("table", "/tables", f"{S_OBJ}.obj_customer"),
             ("table", "/tables", f"{S_OBJ}.obj_account"),
             ("table", "/tables", f"{S_OBJ}.obj_transaction"),
             ("table", "/tables", f"{S_OBJ}.obj_counterparty"),
             ("table", "/tables", f"{S_OBJ}.obj_device_network"),
             ("table", "/tables", f"{S_OBJ}.obj_watchlist_entity"),
             ("table", "/tables", f"{S_LNK}.link_beneficial_ownership"),
             ("table", "/tables", f"{S_LNK}.link_customer_device"),
         ]),
        ("DP_Suspicious_Activity_Package", "Suspicious Activity Monitoring & SAR Package", "AML_Compliance.AML_Investigation", fiu_owners,
         "Governed FIU investigation data product bundling alerts, cases, SAR filings, GNN models, and write-back Action APIs.",
         [
             ("table", "/tables", f"{S_OBJ}.obj_aml_alert"),
             ("table", "/tables", f"{S_OBJ}.obj_investigation_case"),
             ("table", "/tables", f"{S_OBJ}.obj_str_report"),
             ("table", "/tables", f"{S_LNK}.link_alert_transaction"),
             ("table", "/tables", f"{S_LNK}.link_case_alert"),
             ("dashboard", "/dashboards", "aml_workbench_bi.dash_case_investigation_graph"),
             ("mlmodel", "/mlmodels", "aml_ml_platform.model_gnn_mule_account_detector"),
         ]),
        ("DP_Customer_360_KYC", "Customer 360 KYC & UBO Intelligence", "AML_Compliance.KYC_CDD", aml_owners,
         "Entity-resolved KYC profile, UBO shareholding hierarchy, and OFAC/PEP watchlist hit feed.",
         [
             ("table", "/tables", f"{S_OBJ}.obj_customer"),
             ("table", "/tables", f"{S_OBJ}.obj_watchlist_entity"),
             ("table", "/tables", f"{S_LNK}.link_beneficial_ownership"),
             ("table", "/tables", f"{S_LNK}.link_entity_watchlist_hit"),
         ]),
    ]

    for dp_name, dp_display, dom, owners, desc, asset_specs in data_products:
        asset_refs = [r for et, ep, fq in asset_specs if (r := resolve_ref(et, ep, fq))]
        res = om.safe_put(f"DataProduct {dp_name}", "/dataProducts", {
            "name": dp_name,
            "displayName": dp_display,
            "description": desc,
            "domains": [dom],
            "owners": owners,
            "assets": asset_refs,
        })
        # Fallback if OpenMetadata version uses singular 'domain'
        if res is None:
            om.safe_put(f"DataProduct {dp_name} (singular domain)", "/dataProducts", {
                "name": dp_name,
                "displayName": dp_display,
                "description": desc,
                "domain": dom,
                "owners": owners,
                "assets": asset_refs,
            })

    # 7.2 End-to-End Table & Column-Level Lineage
    def add_lineage(
        label: str,
        from_spec: Tuple[str, str, str],
        to_spec: Tuple[str, str, str],
        pipeline_fqn: Optional[str] = None,
        col_mappings: Optional[List[Tuple[List[str], str, str]]] = None,
        sql_query: Optional[str] = None,
    ) -> None:
        src = resolve_ref(*from_spec)
        dst = resolve_ref(*to_spec)
        if not src or not dst:
            print(f"  [WARN] Skipping lineage {label} (missing endpoint)")
            return

        edge: Dict[str, Any] = {"fromEntity": src, "toEntity": dst}
        ld: Dict[str, Any] = {}
        if pipeline_fqn:
            pl_ref = resolve_ref("pipeline", "/pipelines", pipeline_fqn)
            if pl_ref:
                ld["pipeline"] = pl_ref
        if col_mappings:
            ld["columnsLineage"] = [
                {
                    "fromColumns": [f"{from_spec[2]}.{fc}" for fc in from_cols],
                    "toColumn": f"{to_spec[2]}.{to_col}",
                    "function": fn,
                }
                for from_cols, to_col, fn in col_mappings
            ]
        if sql_query:
            ld["sqlQuery"] = sql_query
        if ld:
            edge["lineageDetails"] = ld

        om.safe_put(f"Lineage {label}", "/lineage", {"edge": edge})

    # ODS -> Ontology Objects (with column-level lineage & pipelines!)
    add_lineage(
        "src_cif_customer -> obj_customer",
        ("table", "/tables", f"{S_ODS}.src_cif_customer"),
        ("table", "/tables", f"{S_OBJ}.obj_customer"),
        pipeline_fqn="aml_orchestrator.pl_entity_resolution_customer",
        col_mappings=[
            (["cif_id"], "customer_id", "ENTITY_RESOLUTION_KEY_MAP"),
            (["entity_class"], "customer_type", "DIRECT"),
            (["legal_name"], "full_name", "STANDARDIZE_NAME"),
            (["gov_id_number"], "id_number", "MASK_PII"),
            (["country_of_incorporation"], "nationality", "DIRECT"),
            (["pep_indicator"], "is_pep", "DIRECT"),
        ],
        sql_query="INSERT INTO aml_ontology_objects.obj_customer SELECT resolve_id(cif_id), entity_class, legal_name, gov_id_number, country_of_incorporation, ... FROM ods_core_banking.src_cif_customer",
    )

    add_lineage(
        "src_cif_customer -> link_beneficial_ownership",
        ("table", "/tables", f"{S_ODS}.src_cif_customer"),
        ("table", "/tables", f"{S_LNK}.link_beneficial_ownership"),
        pipeline_fqn="aml_orchestrator.pl_entity_resolution_customer",
    )

    add_lineage(
        "src_cbs_account -> obj_account",
        ("table", "/tables", f"{S_ODS}.src_cbs_account"),
        ("table", "/tables", f"{S_OBJ}.obj_account"),
        pipeline_fqn="aml_orchestrator.pl_entity_resolution_customer",
        col_mappings=[
            (["acct_pk"], "account_id", "DIRECT"),
            (["iban_or_acct_no"], "account_no", "DIRECT"),
            (["ccy_code"], "currency", "DIRECT"),
            (["acct_status"], "status", "DIRECT"),
            (["ledger_balance_usd"], "balance_usd", "DIRECT"),
        ],
    )

    add_lineage(
        "src_cbs_txn_ledger -> obj_transaction",
        ("table", "/tables", f"{S_ODS}.src_cbs_txn_ledger"),
        ("table", "/tables", f"{S_OBJ}.obj_transaction"),
        pipeline_fqn="aml_orchestrator.pl_flink_realtime_txn_monitoring",
        col_mappings=[
            (["posting_id"], "txn_id", "DIRECT"),
            (["debit_acct_pk"], "from_account_id", "DIRECT"),
            (["credit_acct_pk"], "to_account_id", "DIRECT"),
            (["orig_amt", "orig_ccy"], "amount_usd", "FX_CONVERT_TO_USD"),
            (["rail_channel"], "channel", "DIRECT"),
            (["posted_ts"], "txn_timestamp", "DIRECT"),
        ],
        sql_query="SELECT posting_id AS txn_id, fx_to_usd(orig_amt, orig_ccy) AS amount_usd FROM ods_core_banking.src_cbs_txn_ledger",
    )

    add_lineage(
        "topic_core_txn_realtime -> obj_transaction",
        ("topic", "/topics", "aml_kafka_cluster.topic_core_txn_realtime"),
        ("table", "/tables", f"{S_OBJ}.obj_transaction"),
        pipeline_fqn="aml_orchestrator.pl_flink_realtime_txn_monitoring",
    )

    add_lineage(
        "src_cbs_txn_ledger -> obj_counterparty",
        ("table", "/tables", f"{S_ODS}.src_cbs_txn_ledger"),
        ("table", "/tables", f"{S_OBJ}.obj_counterparty"),
        pipeline_fqn="aml_orchestrator.pl_entity_resolution_customer",
        col_mappings=[
            (["ext_beneficiary_name"], "entity_name", "ENTITY_RESOLUTION"),
            (["ext_swift_bic"], "bank_swift_bic", "DIRECT"),
        ],
    )

    add_lineage(
        "src_ebank_login_log -> obj_device_network",
        ("table", "/tables", f"{S_ODS}.src_ebank_login_log"),
        ("table", "/tables", f"{S_OBJ}.obj_device_network"),
        pipeline_fqn="aml_orchestrator.pl_aml_graph_feature_pipeline",
        col_mappings=[
            (["device_fp_hash"], "device_fingerprint", "DIRECT"),
            (["client_ip"], "ip_address", "DIRECT"),
            (["geo_country_iso"], "geo_country", "DIRECT"),
            (["cif_id"], "shared_customer_cnt", "COUNT_DISTINCT_30D"),
        ],
    )

    add_lineage(
        "src_ebank_login_log -> link_customer_device",
        ("table", "/tables", f"{S_ODS}.src_ebank_login_log"),
        ("table", "/tables", f"{S_LNK}.link_customer_device"),
        pipeline_fqn="aml_orchestrator.pl_aml_graph_feature_pipeline",
    )

    add_lineage(
        "src_ext_ofac_watchlist -> obj_watchlist_entity",
        ("table", "/tables", f"{S_ODS}.src_ext_ofac_watchlist"),
        ("table", "/tables", f"{S_OBJ}.obj_watchlist_entity"),
        pipeline_fqn="aml_orchestrator.pl_watchlist_fuzzy_screening",
        col_mappings=[
            (["list_source"], "source_list", "DIRECT"),
            (["primary_name"], "entity_name", "DIRECT"),
            (["alias_names"], "aliases", "DIRECT"),
            (["program_code"], "sanction_program", "DIRECT"),
            (["ingested_at"], "effective_date", "DIRECT"),
        ],
    )

    # Ontology Objects -> Watchlist Hits -> Alerts -> Cases -> STR
    add_lineage(
        "obj_customer -> link_entity_watchlist_hit",
        ("table", "/tables", f"{S_OBJ}.obj_customer"),
        ("table", "/tables", f"{S_LNK}.link_entity_watchlist_hit"),
        pipeline_fqn="aml_orchestrator.pl_watchlist_fuzzy_screening",
    )
    add_lineage(
        "obj_watchlist_entity -> link_entity_watchlist_hit",
        ("table", "/tables", f"{S_OBJ}.obj_watchlist_entity"),
        ("table", "/tables", f"{S_LNK}.link_entity_watchlist_hit"),
        pipeline_fqn="aml_orchestrator.pl_watchlist_fuzzy_screening",
    )

    add_lineage(
        "obj_transaction -> obj_aml_alert",
        ("table", "/tables", f"{S_OBJ}.obj_transaction"),
        ("table", "/tables", f"{S_OBJ}.obj_aml_alert"),
        pipeline_fqn="aml_orchestrator.pl_flink_realtime_txn_monitoring",
        col_mappings=[
            (["amount_usd", "channel"], "alert_score", "STRUCTURING_AND_VELOCITY_RULE_SCORE"),
        ],
    )

    add_lineage(
        "obj_aml_alert -> topic_aml_alert_events",
        ("table", "/tables", f"{S_OBJ}.obj_aml_alert"),
        ("topic", "/topics", "aml_kafka_cluster.topic_aml_alert_events"),
        pipeline_fqn="aml_orchestrator.pl_flink_realtime_txn_monitoring",
    )

    add_lineage(
        "obj_aml_alert -> obj_investigation_case",
        ("table", "/tables", f"{S_OBJ}.obj_aml_alert"),
        ("table", "/tables", f"{S_OBJ}.obj_investigation_case"),
        pipeline_fqn="aml_orchestrator.pl_aml_graph_feature_pipeline",
        col_mappings=[
            (["customer_id"], "primary_customer_id", "CASE_SUBJECT_CONSOLIDATION"),
            (["alert_score"], "priority", "MAX_SCORE_PRIORITY_BUCKET"),
        ],
    )

    add_lineage(
        "obj_transaction -> obj_investigation_case",
        ("table", "/tables", f"{S_OBJ}.obj_transaction"),
        ("table", "/tables", f"{S_OBJ}.obj_investigation_case"),
        pipeline_fqn="aml_orchestrator.pl_aml_graph_feature_pipeline",
        col_mappings=[
            (["amount_usd"], "total_suspicious_amount_usd", "SUM_LINKED_SUSPICIOUS_TXNS"),
        ],
    )

    add_lineage(
        "obj_investigation_case -> obj_str_report",
        ("table", "/tables", f"{S_OBJ}.obj_investigation_case"),
        ("table", "/tables", f"{S_OBJ}.obj_str_report"),
        col_mappings=[
            (["case_id"], "case_id", "DIRECT"),
        ],
    )

    # Ontology Objects -> ML Models -> Alerts/Customer Risk
    add_lineage(
        "obj_customer -> model_customer_dynamic_risk_score",
        ("table", "/tables", f"{S_OBJ}.obj_customer"),
        ("mlmodel", "/mlmodels", "aml_ml_platform.model_customer_dynamic_risk_score"),
    )
    add_lineage(
        "obj_transaction -> model_customer_dynamic_risk_score",
        ("table", "/tables", f"{S_OBJ}.obj_transaction"),
        ("mlmodel", "/mlmodels", "aml_ml_platform.model_customer_dynamic_risk_score"),
    )
    add_lineage(
        "link_beneficial_ownership -> model_customer_dynamic_risk_score",
        ("table", "/tables", f"{S_LNK}.link_beneficial_ownership"),
        ("mlmodel", "/mlmodels", "aml_ml_platform.model_customer_dynamic_risk_score"),
    )
    add_lineage(
        "obj_device_network -> model_gnn_mule_account_detector",
        ("table", "/tables", f"{S_OBJ}.obj_device_network"),
        ("mlmodel", "/mlmodels", "aml_ml_platform.model_gnn_mule_account_detector"),
    )
    add_lineage(
        "link_customer_device -> model_gnn_mule_account_detector",
        ("table", "/tables", f"{S_LNK}.link_customer_device"),
        ("mlmodel", "/mlmodels", "aml_ml_platform.model_gnn_mule_account_detector"),
    )
    add_lineage(
        "model_gnn_mule_account_detector -> obj_aml_alert",
        ("mlmodel", "/mlmodels", "aml_ml_platform.model_gnn_mule_account_detector"),
        ("table", "/tables", f"{S_OBJ}.obj_aml_alert"),
    )

    # Ontology Objects -> Dashboards
    add_lineage(
        "obj_aml_alert -> dash_aml_executive_overview",
        ("table", "/tables", f"{S_OBJ}.obj_aml_alert"),
        ("dashboard", "/dashboards", "aml_workbench_bi.dash_aml_executive_overview"),
    )
    add_lineage(
        "obj_investigation_case -> dash_case_investigation_graph",
        ("table", "/tables", f"{S_OBJ}.obj_investigation_case"),
        ("dashboard", "/dashboards", "aml_workbench_bi.dash_case_investigation_graph"),
    )
    add_lineage(
        "link_beneficial_ownership -> dash_case_investigation_graph",
        ("table", "/tables", f"{S_LNK}.link_beneficial_ownership"),
        ("dashboard", "/dashboards", "aml_workbench_bi.dash_case_investigation_graph"),
    )
    add_lineage(
        "obj_str_report -> dash_regulatory_str_sla",
        ("table", "/tables", f"{S_OBJ}.obj_str_report"),
        ("dashboard", "/dashboards", "aml_workbench_bi.dash_regulatory_str_sla"),
    )


# ---------------------------------------------------------------------------
# MODULE 8: Data Quality Test Suites, Test Cases & Pass/Fail Results
# ---------------------------------------------------------------------------


def seed_module_8_data_quality(om: OpenMetadataClient, refs: Dict[str, Any]) -> None:
    print("\n=== MODULE 8: Data Quality (Test Suites, Test Cases & Realistic Pass/Fail Results) ===")
    S_OBJ = "bank_data_platform.enterprise_aml_dw.aml_ontology_objects"
    steward_owners = [{"id": refs["users"]["data_steward"]["id"], "type": "user"}] if "data_steward" in refs["users"] else []

    def ensure_basic_suite(table_fqn: str) -> Optional[str]:
        payload = {
            "name": f"{table_fqn}.testSuite",
            "description": f"Automated AML Ontology quality test suite for {table_fqn}.",
            "basicEntityReference": table_fqn,
        }
        res = om.safe_put(f"TestSuite {table_fqn.split('.')[-1]}", "/dataQuality/testSuites/basic", payload)
        if res:
            return res.get("fullyQualifiedName") or res.get("name")
        return f"{table_fqn}.testSuite"

    def add_test_and_results(
        table_fqn: str,
        tc_name: str,
        tc_display: str,
        tc_desc: str,
        test_def: str,
        column: Optional[str],
        params: List[Dict[str, str]],
        history: List[Tuple[float, str, str, Dict[str, str]]],
    ) -> None:
        entity_link = f"<#E::table::{table_fqn}::columns::{column}>" if column else f"<#E::table::{table_fqn}>"
        payload = {
            "name": tc_name,
            "displayName": tc_display,
            "description": tc_desc,
            "entityLink": entity_link,
            "testDefinition": test_def,
            "parameterValues": params,
            "owners": steward_owners,
        }
        res = om.safe_put(f"TestCase {tc_name}", "/dataQuality/testCases", payload)
        if not res:
            res = om.get_by_name("/dataQuality/testCases", f"{table_fqn}.{tc_name}")
        tc_fqn = res["fullyQualifiedName"] if res and "fullyQualifiedName" in res else f"{table_fqn}.{tc_name}"
        encoded_fqn = urllib.parse.quote(tc_fqn, safe="")

        for offset_h, status, msg, values in history:
            result_payload = {
                "timestamp": now_ms(offset_h),
                "testCaseStatus": status,
                "result": msg,
                "testResultValue": [{"name": k, "value": v} for k, v in values.items()],
            }
            try:
                om.request(
                    "POST",
                    f"/dataQuality/testCases/testCaseResults/{encoded_fqn}",
                    result_payload,
                )
                om.stats["ok"] += 1
                print(f"  [OK]   TestResult {tc_name} ({status})")
            except Exception as e:
                om.safe_put(
                    f"TestResult {tc_name} ({status}) [fallback]",
                    f"/dataQuality/testCases/{encoded_fqn}/testCaseResult",
                    result_payload,
                )

    # Create basic test suites for core Ontology Object tables
    for tbl in ["obj_customer", "obj_transaction", "obj_watchlist_entity", "obj_aml_alert", "obj_str_report"]:
        ensure_basic_suite(f"{S_OBJ}.{tbl}")

    # 1. obj_customer tests
    add_test_and_results(
        f"{S_OBJ}.obj_customer",
        "customer_id_must_be_unique",
        "Customer Primary Key Uniqueness",
        "Ensures Entity Resolution produces strictly unique canonical customer_id keys with zero duplicates.",
        "columnValuesToBeUnique", "customer_id", [],
        [
            (-24, "Success", "Found 465,120 unique values out of 465,120 rows (0 duplicates).", {"uniqueCount": "465120"}),
            (-1, "Success", "Found 465,200 unique values out of 465,200 rows (0 duplicates).", {"uniqueCount": "465200"}),
        ],
    )

    add_test_and_results(
        f"{S_OBJ}.obj_customer",
        "kyc_id_number_not_null",
        "KYC Government ID Completeness",
        "Validates FATF Recommendation 10 KYC completeness: every onboarded customer must hold a verified government/tax ID.",
        "columnValuesToBeNotNull", "id_number", [],
        [
            (-24, "Success", "Found 0 null values in id_number across 465,120 customer objects.", {"nullCount": "0"}),
            (-1, "Success", "Found 0 null values in id_number across 465,200 customer objects.", {"nullCount": "0"}),
        ],
    )

    add_test_and_results(
        f"{S_OBJ}.obj_customer",
        "risk_rating_allowed_enum",
        "Customer Risk Rating Valid Taxonomy",
        "Ensures risk_rating strictly conforms to standardized AML risk tiers (HIGH, MEDIUM, LOW).",
        "columnValuesToBeInSet", "risk_rating",
        [{"name": "allowedValues", "value": "['HIGH', 'MEDIUM', 'LOW']"}, {"name": "matchEnum", "value": "true"}],
        [
            (-1, "Success", "100% of 465,200 rows match allowed risk rating set {HIGH, MEDIUM, LOW}.", {"allowedValueCount": "465200"}),
        ],
    )

    # 2. obj_transaction tests
    add_test_and_results(
        f"{S_OBJ}.obj_transaction",
        "txn_amount_usd_positive",
        "Normalized Transaction Amount Positive Range",
        "Prevents negative or zero-value corrupted postings from distorting Structuring and Pass-Through velocity calculations.",
        "columnValuesToBeBetween", "amount_usd",
        [{"name": "minValue", "value": "0.01"}, {"name": "maxValue", "value": "500000000"}],
        [
            (-24, "Success", "All 18,390,000 transactions fall within [$0.01, $500,000,000].", {"minValue": "0.50", "maxValue": "48500000.00"}),
            (-1, "Success", "All 18,450,000 transactions fall within [$0.01, $500,000,000].", {"minValue": "0.50", "maxValue": "48500000.00"}),
        ],
    )

    add_test_and_results(
        f"{S_OBJ}.obj_transaction",
        "txn_currency_iso_4217_regex",
        "ISO-4217 Currency Code Format Check",
        "Ensures all transaction currency codes match valid 3-letter uppercase ISO-4217 format prior to FX conversion.",
        "columnValuesToMatchRegex", "currency",
        [{"name": "regex", "value": "^[A-Z]{3}$"}],
        [
            (-1, "Success", "100% of rows match ISO-4217 regex ^[A-Z]{3}$.", {"matchCount": "18450000"}),
        ],
    )

    add_test_and_results(
        f"{S_OBJ}.obj_transaction",
        "txn_daily_volume_continuity",
        "Core Payment Feed Continuity (No Drop-off)",
        "Monitors daily transaction ingestion volume to detect silent upstream Core Banking pipeline outages that would blind AML monitoring.",
        "tableRowCountToBeBetween", None,
        [{"name": "minValue", "value": "10000000"}, {"name": "maxValue", "value": "50000000"}],
        [
            (-1, "Success", "Observed 18,450,000 rows within expected operational corridor [10M, 50M].", {"rowCount": "18450000"}),
        ],
    )

    # 3. obj_watchlist_entity — INTENTIONAL FAILURE for realistic AML Governance Demo!
    add_test_and_results(
        f"{S_OBJ}.obj_watchlist_entity",
        "ofac_watchlist_24h_freshness_sla",
        "OFAC/UN Sanctions Watchlist 24-Hour Freshness SLA",
        "Regulatory control requiring at least 1 refreshed sanctions/PEP record within the past 24 hours. Failure escalates an immediate Compliance Operations incident.",
        "tableRowInsertedCountToBeBetween", None,
        [
            {"name": "min", "value": "1"},
            {"name": "max", "value": "50000"},
            {"name": "columnName", "value": "effective_date"},
            {"name": "rangeType", "value": "DAY"},
            {"name": "rangeInterval", "value": "1"},
        ],
        [
            (-48, "Success", "Ingested 412 updated OFAC SDN & PEP records in the last 24h.", {"rowCount": "412"}),
            (-24, "Success", "Ingested 185 updated OFAC SDN & PEP records in the last 24h.", {"rowCount": "185"}),
            (-0.5, "Failed", "SLA BREACH: Found 0 new watchlist records inserted in the past 24 hours (last effective_date = 2026-12-07T03:00:00Z). Upstream OFAC SFTP feed stalled!", {"rowCount": "0"}),
        ],
    )

    # 4. obj_aml_alert tests
    add_test_and_results(
        f"{S_OBJ}.obj_aml_alert",
        "alert_score_bounds_0_to_100",
        "AML Alert Score Bounded [0, 100]",
        "Verifies composite rule and GNN alert scores stay normalized between 0 and 100 for downstream case prioritization.",
        "columnValuesToBeBetween", "alert_score",
        [{"name": "minValue", "value": "0"}, {"name": "maxValue", "value": "100"}],
        [
            (-1, "Success", "All 34,820 alert scores bounded within [0, 100] (min=4.2, max=98.7).", {"minValue": "4.2", "maxValue": "98.7"}),
        ],
    )

    # 5. obj_str_report tests
    add_test_and_results(
        f"{S_OBJ}.obj_str_report",
        "str_case_id_not_null",
        "SAR/STR Case Traceability Check",
        "Regulatory audit rule ensuring every submitted SAR/STR filing maintains a non-null foreign key to its originating FIU Investigation Case.",
        "columnValuesToBeNotNull", "case_id", [],
        [
            (-1, "Success", "100% of 918 SAR/STR filings link cleanly to a parent InvestigationCase.", {"nullCount": "0"}),
        ],
    )

    add_test_and_results(
        f"{S_OBJ}.obj_str_report",
        "str_regulator_ref_unique",
        "FinCEN BSA Reference Uniqueness",
        "Prevents duplicate regulatory submissions by enforcing uniqueness on FinCEN BSA confirmation reference numbers.",
        "columnValuesToBeUnique", "regulator_ref_no", [],
        [
            (-1, "Success", "All 918 FinCEN BSA confirmation numbers are strictly unique.", {"uniqueCount": "918"}),
        ],
    )


# ---------------------------------------------------------------------------
# Main Entrypoint
# ---------------------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed Banking AML Operational Ontology Demo into OpenMetadata (100% English).")
    parser.add_argument("--url", default=os.environ.get("OM_URL", "http://localhost:8585"), help="OpenMetadata server base URL (default: http://localhost:8585)")
    parser.add_argument("--token", default=os.environ.get("OM_TOKEN"), help="OpenMetadata JWT Bearer Token (or set OM_TOKEN env var)")
    parser.add_argument("--email", default=os.environ.get("OM_EMAIL", "admin@open-metadata.org"), help="Admin email for login if --token is omitted")
    parser.add_argument("--password", default=os.environ.get("OM_PASSWORD", "admin"), help="Admin password for login if --token is omitted")
    args = parser.parse_args()

    print(f"Connecting to OpenMetadata at: {args.url}")
    om = OpenMetadataClient(args.url, token=args.token)

    if not om.token:
        print(f"No JWT token provided — authenticating via /users/login as {args.email} ...")
        try:
            om.login(args.email, args.password)
            print("  [OK]   Authenticated successfully.")
        except Exception as e:
            print(f"  [ERROR] Authentication failed: {e}")
            print("Tip: Pass --token <JWT> or export OM_TOKEN=<JWT> (from OpenMetadata Settings -> Bots -> ingestion-bot).")
            return 1

    refs = seed_module_1_org_and_domains(om)
    seed_module_2_classifications(om)
    has_cp = seed_module_3_custom_properties(om)
    seed_module_4_semantic_layer(om, refs, has_cp)
    seed_module_5_data_assets(om, refs, has_cp)
    seed_module_6_kinetic_layer(om, refs, has_cp)
    seed_module_7_products_and_lineage(om, refs)
    seed_module_8_data_quality(om, refs)

    print("\n============================================================")
    print("AML Operational Ontology Demo Seeding Complete!")
    print(f"Summary -> OK: {om.stats['ok']} | Skipped: {om.stats['warn']} | Failed: {om.stats['fail']}")
    print("============================================================")
    return 0 if om.stats["fail"] == 0 else 2


if __name__ == "__main__":
    sys.exit(main())
