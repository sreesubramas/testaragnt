#!/usr/bin/env python3
"""Build Workload03's Confluence .doc forms and editable architecture from workload.json."""
from __future__ import annotations

import copy
import hashlib
import json
import quopri
import re
import subprocess
from email import policy
from email.generator import BytesGenerator
from email.parser import BytesParser
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET

from bs4 import BeautifulSoup

HERE = Path(__file__).resolve().parent
TEMPLATES = HERE.parent / "templates"
SPEC = json.loads((HERE / "workload.json").read_text(encoding="utf-8"))


def row_cells(row):
    return row.find_all(["td", "th"], recursive=False)


def set_cell(cell, value, soup):
    cell.clear()
    span = soup.new_tag("span")
    span.string = str(value)
    if "TBD" in str(value) or "FALLBACK" in str(value):
        span["style"] = "background-color:#fff2a8;color:#222;"
    cell.append(span)


def update_form(name, fill):
    source = TEMPLATES / name
    original = BytesParser(policy=policy.default).parsebytes(source.read_bytes())
    html_part = next(p for p in original.walk() if p.get_content_type() == "text/html")
    soup = BeautifulSoup(html_part.get_content(), "html.parser")
    fill(soup)
    html_part.set_payload(quopri.encodestring(str(soup).encode("utf-8")).decode("ascii"))
    sink = BytesIO()
    BytesGenerator(sink, policy=policy.SMTP).flatten(original)
    output = HERE / name
    document = sink.getvalue().replace(b"Content-Type: multipart/related; \r\n", b"Content-Type: multipart/related;\r\n", 1)
    output.write_bytes(document)
    verify = BytesParser(policy=policy.default).parsebytes(output.read_bytes())
    assert verify.get_content_type() == original.get_content_type()
    for a, b in zip(original.walk(), verify.walk()):
        if a.get_content_type() != "text/html":
            assert a.get_payload(decode=True) == b.get_payload(decode=True), name
    return soup


def fill_onboarding(soup):
    tables = soup.find_all("table")
    assert len(tables) == 6
    meeting = tables[0].find_all("tr")[1]
    set_cell(row_cells(meeting)[0], "TBD - kickoff not scheduled", soup)
    set_cell(row_cells(meeting)[1], "TBD - invite Thomas Brandt, DevOps, AD, WMS, security and network owners", soup)
    spec_keys = {"Environments", "High Availability", "Loadbalancing", "Disaster Recovery (RPO / RTO)"}
    for index, mapping in ((1, SPEC["onboarding_fields"]), (2, SPEC["onboarding_fields"]), (3, SPEC["access_roles"])):
        matched = set()
        for row in tables[index].find_all("tr")[1:]:
            cells = row_cells(row)
            label = cells[0].get_text(" ", strip=True)
            if label in mapping:
                set_cell(cells[1], mapping[label], soup)
                matched.add(label)
        expected = (set(mapping) - spec_keys) if index == 1 else (spec_keys if index == 2 else set(mapping))
        assert matched == expected, (index, expected - matched, matched - expected)
    update_row = tables[4].find_all("tr")[1]
    set_cell(row_cells(update_row)[2], SPEC["update_schedule"], soup)
    backup_row = tables[5].find_all("tr")[1]
    set_cell(row_cells(backup_row)[2], SPEC["vm_backup_schedule"], soup)


def fill_technical(soup):
    tables = soup.find_all("table")
    assert len(tables) == 2
    remaining = set(SPEC["technical_answers"])
    for row in tables[0].find_all("tr")[1:]:
        cells = row_cells(row)
        key = cells[0].get_text(" ", strip=True)
        if key not in SPEC["technical_answers"]:
            raise ValueError(f"Unmapped technical question: {key}")
        set_cell(cells[1], SPEC["technical_answers"][key], soup)
        remaining.remove(key)
    assert not remaining, remaining
    for row in tables[1].find_all("tr")[1:]:
        cells = row_cells(row)
        question = cells[0].get_text(" ", strip=True)
        if question.startswith("System Design Requested"):
            answer = SPEC["sap_environment_answer"]
        elif question.startswith("Interface definition requirements"):
            answer = SPEC["sap_interface_answer"]
        elif question.startswith("System Copy / Backup Restore Requirements"):
            answer = SPEC["sap_backup_answer"]
        elif question.startswith("User Requirements"):
            answer = SPEC["sap_identity_answer"]
        else:
            answer = SPEC["sap_answers"]
        set_cell(cells[1], answer, soup)


def fill_matrix(soup):
    tables = soup.find_all("table")
    assert len(tables) == 2
    blank = tables[0].find_all("tr")[1]
    assert len(row_cells(blank)) == 6
    prototype = copy.deepcopy(blank)
    tail = blank
    for i, data in enumerate(SPEC["communication_rules"]):
        assert len(data) == 6
        row = blank if i == 0 else copy.deepcopy(prototype)
        if i:
            tail.insert_after(row)
        for cell, value in zip(row_cells(row), data):
            set_cell(cell, value, soup)
        tail = row


def validate_naming():
    schema = {r["resourceType"]: r for r in json.loads((TEMPLATES / "schema.naming.json").read_text())}
    names = SPEC["naming"]
    for resource_type, key in (
        ("azurerm_resource_group", "resource_group_pattern"),
        ("azurerm_virtual_network", "virtual_network_pattern"),
        ("azurerm_linux_virtual_machine", "linux_vm_pattern"),
        ("azurerm_storage_account", "storage_pattern"),
        ("azurerm_key_vault", "key_vault_pattern"),
    ):
        rule = schema[resource_type]
        proposed = re.sub(r" \(.*", "", names[key])
        assert rule["minLength"] <= len(proposed) <= rule["maxLength"], (key, proposed)
        if rule["validationRegex"]:
            assert re.fullmatch(rule["validationRegex"], proposed), (key, proposed)
    assert "azurerm_postgresql_flexible_server" not in schema


def diagram():
    primary = SPEC["proposal"]["primary_region"].split(" (")[0]
    secondary = SPEC["proposal"]["secondary_region"].split(" (")[0]
    nodes = [
        ("tech", "Technicians\\nDE / FR ~400", 35, 65, "#dfedff"),
        ("wms", "Wuppertal WMS\\nhourly stock", 35, 210, "#dfedff"),
        ("ad", "On-prem AD\\nKerberos / DNS", 35, 355, "#dfedff"),
        ("app", f"{primary}\\nPrivate LB + RHEL 9 / Java 17\\n2+ zone-separated app VMs", 385, 65, "#dbf2e3"),
        ("sftp", "SPX SFTP ingress VMs\\nprivate internal LB", 385, 210, "#dbf2e3"),
        ("stock", "EU Blob stock landing\\nidempotent import", 685, 210, "#dbf2e3"),
        ("db", "Private PostgreSQL\\n~50 GB, zone HA", 685, 65, "#dbf2e3"),
        ("dr", f"{secondary} DR\\nwarm async DB replica + app", 1000, 55, "#fff0d6"),
        ("drfiles", f"{secondary} file DR\\nEU stock landing + private SFTP LB", 1000, 500, "#fff0d6"),
        ("backup", "EU backup vault\\nmonthly x 6 months", 1000, 195, "#fff0d6"),
        ("dhl", "DHL shipping API\\nHTTPS via controlled egress", 1000, 345, "#fce4df"),
        ("secrets", "EU Key Vault / monitoring\\nprivate services", 685, 355, "#dbf2e3"),
    ]
    edges = [
        ("tech", "app", "HTTPS 443 / SPNEGO"), ("app", "ad", "WAN / Kerberos"),
        ("wms", "sftp", "SFTP 22 / WAN"), ("sftp", "stock", "durable file"),
        ("stock", "app", "hourly import"), ("app", "db", "TLS 5432"),
        ("app", "dhl", "HTTPS 443 / shipment"), ("app", "secrets", "secret + logs"),
        ("db", "dr", "async; lag monitored"), ("db", "backup", "retained point"),
        ("stock", "drfiles", "EU copy + checkpoint"), ("wms", "drfiles", "SFTP 22 on failover"),
        ("drfiles", "dr", "replay accepted files"),
    ]
    dot = ['digraph SPX { graph [rankdir=TB,bgcolor="white",pad=0.35,nodesep=0.55,ranksep=0.6]; node [shape=box,style="rounded,filled",fontname="Arial",fontsize=15,color="#426174",margin="0.20,0.12"]; edge [fontname="Arial",fontsize=11,color="#42566b",arrowsize=0.8];']
    for ident, label, _x, _y, color in nodes:
        dot.append(f'{ident} [label={json.dumps(label.replace(chr(92) + "n", chr(10)))},fillcolor="{color}"];')
    for src, dst, label in edges:
        dot.append(f'{src} -> {dst} [label={json.dumps(label)}];')
    dot.append('label="SPX / proposed Azure EU architecture - design targets require validation";labelloc=t;fontname="Arial";fontsize=17; }')
    result = subprocess.run(["dot", "-Tpng", "-o", str(HERE / "architecture.png")], input="\n".join(dot).encode(), capture_output=True)
    if result.returncode:
        raise RuntimeError(result.stderr.decode())
    mxfile = ET.Element("mxfile", host="app.diagrams.net", type="device")
    page = ET.SubElement(mxfile, "diagram", id="spx", name="SPX proposed EU architecture")
    model = ET.SubElement(page, "mxGraphModel", dx="1400", dy="900", grid="1", gridSize="10", page="1", pageScale="1", pageWidth="1450", pageHeight="740")
    root = ET.SubElement(model, "root")
    ET.SubElement(root, "mxCell", id="0")
    ET.SubElement(root, "mxCell", id="1", parent="0")
    for ident, label, x, y, color in nodes:
        cell = ET.SubElement(root, "mxCell", id=ident, value=label.replace("\\n", "<br>"), style=f"rounded=1;whiteSpace=wrap;html=1;fillColor={color};strokeColor=#426174;fontSize=13;", vertex="1", parent="1")
        ET.SubElement(cell, "mxGeometry", x=str(x), y=str(y), width="240", height="90", **{"as": "geometry"})
    for n, (src, dst, label) in enumerate(edges):
        cell = ET.SubElement(root, "mxCell", id=f"e{n}", value=label, style="endArrow=block;html=1;rounded=1;fontSize=11;", edge="1", source=src, target=dst, parent="1")
        ET.SubElement(cell, "mxGeometry", relative="1", **{"as": "geometry"})
    ET.ElementTree(mxfile).write(HERE / "architecture.drawio", encoding="utf-8", xml_declaration=True)
    assert (HERE / "architecture.png").stat().st_size > 1000
    ET.parse(HERE / "architecture.drawio")


def readme():
    names = SPEC["naming"]
    text = f'''# {SPEC["workload_folder"]} - SPX / Service Parts Exchange

**Status:** proposed EU Azure onboarding design only; no resources provisioned or business approval given. Requested {SPEC["input_date"]}; Kobold After-Sales; business owner {SPEC["business_owner"]}. Source of truth: [workload.json](workload.json). Rebuild from repository root with `python3 Workload03/build.py` (requires `beautifulsoup4` and Graphviz `dot`).

## Artifacts

- [Filled onboarding sheet](CO+_+Onboarding+sheet.doc) - all general, specification, access, maintenance and backup cells completed or explicitly TBD.
- [Filled technical documentation](CO+_+Technical+documentation.doc) - infrastructure and application answers; SAP-only identifiers and copy/transport fields marked not applicable; requested DEV/QAS/PRD and interfaces filled.
- [Filled communication matrix](CO+_+Communication+matrix.doc) - {len(SPEC["communication_rules"])} requested flows, all template default rules preserved.
- [Architecture PNG](architecture.png) and [editable draw.io](architecture.drawio) - same topology generated from the spec.
- [Build script](build.py) - reproducible generation from templates and workload.json.

## Naming and placement

The repository's [naming schema](../templates/schema.naming.json) is authoritative for listed Azure types. **Patterns, not reserved resource names** (org prefix, tenant scope and global uniqueness TBD):

| Resource | Example pattern | Authority |
|---|---|---|
| Resource group | {names["resource_group_pattern"]} | schema.naming.json |
| Virtual network | {names["virtual_network_pattern"]} | schema.naming.json |
| RHEL VM | {names["linux_vm_pattern"]} | schema.naming.json |
| Storage | {names["storage_pattern"]} | schema.naming.json; global availability TBD |
| Key Vault | {names["key_vault_pattern"]} | schema.naming.json; global availability TBD |
| PostgreSQL Flexible Server | {names["postgresql_flexible_server_pattern"]} | **Fallback, no flexible-server entry in schema** |

DEV, QAS and PRD use distinct infrastructure, identities, data and pipeline approvals. Germany West Central PRD and France Central DR are proposed EU locations, not approved allocations. No production data is to be copied into lower environments without de-identification and approval.

## Design and acceptance

{SPEC["proposal"]["app_tier"]}. {SPEC["proposal"]["file_tier"]}. {SPEC["proposal"]["database_tier"]}. {SPEC["proposal"]["dr"]}.

The 99.95% availability, <=1-hour RPO and <=4-hour RTO are **targets to prove**, not guarantees. Synthetic user journeys, zonal/region-failure drills, time-based replication-lag and stock-file copy checkpoints, WMS failover/replay and recoverable monthly backup points for six months must be tested in QAS. Sunday after 22:00 CET/CEST is a proposed change window, not an automatic SLO exclusion. The GA PostgreSQL long-term backup offering is separate from PITR; its weekly backup cadence and policy retention must be checked for a monthly six-month audit point. Current vendor references: {SPEC["references"][0]} and {SPEC["references"][1]}.

## Decisions / open items

'''
    text += "\n".join(f"- {item}" for item in SPEC["open_items"])
    text += "\n\n**No secrets, employee UPNs, service IP addresses or data classification were invented.** Values marked TBD require the named owners' input before Terraform apply.\n"
    (HERE / "README.md").write_text(text, encoding="utf-8")


def main():
    validate_naming()
    forms = (
        ("CO+_+Onboarding+sheet.doc", fill_onboarding),
        ("CO+_+Technical+documentation.doc", fill_technical),
        ("CO+_+Communication+matrix.doc", fill_matrix),
    )
    for name, fill in forms:
        soup = update_form(name, fill)
        assert soup.find("table")
        print("built", name, hashlib.sha256((HERE / name).read_bytes()).hexdigest()[:12])
    diagram()
    readme()
    print("built architecture.png, architecture.drawio, README.md")


if __name__ == "__main__":
    main()
