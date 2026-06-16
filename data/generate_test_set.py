import json
from pathlib import Path

# Create directories
contracts_dir = Path(__file__).resolve().parent / "sample_contracts"
contracts_dir.mkdir(parents=True, exist_ok=True)

# 1. Write Acme NDA
acme_nda_content = """# MUTUAL NON-DISCLOSURE AGREEMENT
Version: 1.2
Effective Date: March 15, 2025
Jurisdiction: Delaware

This Mutual Non-Disclosure Agreement ("Agreement") is entered into between Acme Corp, a Delaware corporation ("Acme"), and Beta Inc, a California corporation ("Beta"), collectively referred to as the "Parties".

## Section 1. Purpose
The Parties wish to explore a potential business relationship of mutual interest. In connection with this, each party may disclose certain proprietary and confidential information to the other party.

## Section 2. Definition of Confidential Information
"Confidential Information" means any information disclosed by either party ("Disclosing Party") to the other party ("Receiving Party") that is marked as "Confidential" or "Proprietary", or should reasonably be understood to be confidential given the nature of the information. This includes, without limitation, source code, product plans, pricing lists, customer data, and marketing strategies.

## Section 3. Exceptions to Confidentiality
Confidential Information does not include information that:
(a) is or becomes publicly known through no breach of this Agreement by the Receiving Party;
(b) was already in the Receiving Party's possession prior to disclosure without an obligation of confidentiality;
(c) is independently developed by the Receiving Party without reference to or reliance on the Disclosing Party's Confidential Information; or
(d) is rightfully obtained by the Receiving Party from a third party without restriction.

## Section 4. Obligations of the Receiving Party
The Receiving Party shall:
(a) use the Confidential Information solely for the Purpose described in Section 1;
(b) protect the Confidential Information using at least the same degree of care it uses to protect its own confidential information, but in no event less than a reasonable degree of care; and
(c) restrict disclosure of Confidential Information to employees, agents, and subcontractors who need to know and are bound by confidentiality obligations no less restrictive than those herein.

## Section 5. Term and Termination
This Agreement shall remain in effect for a period of two (2) years from the Effective Date, unless terminated earlier by either party with thirty (30) days written notice. The Receiving Party's obligations under this Agreement with respect to Confidential Information shall survive termination and expire five (5) years after the date of disclosure.

## Section 6. Return of Materials
Within fifteen (15) days of a written request by the Disclosing Party, the Receiving Party shall return or destroy all physical and electronic copies of the Confidential Information, and certify such destruction in writing.

## Section 7. Dispute Resolution
Any dispute arising out of this Agreement shall be resolved in the state and federal courts located in Wilmington, Delaware, and the Parties hereby consent to the personal jurisdiction thereof.
"""

with open(contracts_dir / "acme_nda.md", "w", encoding="utf-8") as f:
    f.write(acme_nda_content)

# 2. Write Omega Services Agreement
omega_agreement_content = """# MASTER SERVICES AGREEMENT
Version: 2.1
Effective Date: September 1, 2025
Jurisdiction: New York

This Master Services Agreement ("Agreement") is entered into by and between Omega Technologies, a New York corporation ("Omega"), and Zeta Systems, a Texas corporation ("Zeta").

## Section 1. Services Provided
Omega agrees to provide software engineering and consulting services to Zeta as described in individual Statements of Work (SOWs) executed under this Agreement.

## Section 2. Payment Terms
Zeta shall pay Omega all fees specified in the SOW within thirty (30) days from the invoice date. Late payments shall accrue interest at a rate of 1.5% per month or the maximum rate permitted by law, whichever is lower. All prices are in US Dollars and exclusive of applicable taxes.

## Section 3. Term of Agreement
This Agreement commences on the Effective Date and shall continue for an initial term of one (1) year.

## Section 4. Auto Renewal
Upon expiration of the initial term, this Agreement shall automatically renew for successive one (1) year periods, unless either party provides written notice of non-renewal at least sixty (60) days prior to the end of the then-current term.

## Section 5. Indemnification
Omega shall indemnify, defend, and hold harmless Zeta from any third-party claims alleging that the services infringe any patent, copyright, or trade secret. Zeta shall promptly notify Omega of any such claim and grant Omega sole control over the defense and settlement of the claim.

## Section 6. Limitation of Liability
Except for breach of confidentiality or indemnification obligations under Section 5, in no event shall either party's aggregate liability exceed the total fees paid by Zeta to Omega in the twelve (12) month period preceding the event giving rise to liability.

## Section 7. Governing Law
This Agreement and all disputes arising out of it shall be governed by and construed in accordance with the laws of the State of New York, without regard to conflicts of law principles.
"""

with open(contracts_dir / "omega_services_agreement.md", "w", encoding="utf-8") as f:
    f.write(omega_agreement_content)

# 3. Generate 100 Golden Test Set Questions
# We will create 50 questions for Acme NDA and 50 questions for Omega Services Agreement.
# We'll use variations of phrasing to make it a realistic golden test set.

questions = []

# Acme NDA Questions (50 questions)
acme_templates = [
    ("What is the definition of confidential information under the Acme NDA?", "Section 2", "confidentiality"),
    ("How is confidential information defined in the contract?", "Section 2", "confidentiality"),
    ("Does confidential information include code or customer data?", "Section 2", "confidentiality"),
    ("Under what section is proprietary information defined?", "Section 2", "confidentiality"),
    ("What items are considered confidential by Acme and Beta?", "Section 2", "confidentiality"),
    
    ("What are the exceptions to the confidentiality obligations?", "Section 3", "confidentiality"),
    ("When is information not considered confidential under this agreement?", "Section 3", "confidentiality"),
    ("Does confidentiality apply to publicly known information?", "Section 3", "confidentiality"),
    ("Is independently developed information excluded from confidentiality?", "Section 3", "confidentiality"),
    ("Can I share information that I already possessed before signing?", "Section 3", "confidentiality"),
    
    ("What are the obligations of the receiving party under Section 4?", "Section 4", "confidentiality"),
    ("How must Beta protect the confidential information?", "Section 4", "confidentiality"),
    ("Can Beta disclose the information to subcontractors?", "Section 4", "confidentiality"),
    ("What degree of care is required to protect confidential materials?", "Section 4", "confidentiality"),
    ("Is the receiving party restricted in how they use the information?", "Section 4", "confidentiality"),
    
    ("What is the term of the Acme NDA?", "Section 5", "termination"),
    ("When does the mutual NDA terminate?", "Section 5", "termination"),
    ("How long do the confidentiality obligations survive after termination?", "Section 5", "termination"),
    ("How many years is the contract active from the effective date?", "Section 5", "termination"),
    ("What is the notice period required to terminate the Acme agreement?", "Section 5", "termination"),
    
    ("How many days do we have to return or destroy confidential materials?", "Section 6", "general"),
    ("What happens to the materials upon written request by the disclosing party?", "Section 6", "general"),
    ("Does Section 6 require a certification of destruction?", "Section 6", "general"),
    ("What is the timeline for returning Acme physical materials?", "Section 6", "general"),
    ("Can I keep electronic copies of the files after termination?", "Section 6", "general"),
    
    ("Where will disputes be resolved under the Acme agreement?", "Section 7", "governing_law"),
    ("What is the governing law of the Acme NDA?", "General", "governing_law"), # Intro contains Delaware
    ("Which courts have jurisdiction over Acme NDA conflicts?", "Section 7", "governing_law"),
    ("Where is the jurisdiction for Beta and Acme?", "General", "governing_law"),
    ("Do the parties consent to personal jurisdiction in Wilmington, Delaware?", "Section 7", "governing_law"),
]

# Replicate and vary templates to reach 50
for i in range(50):
    template = acme_templates[i % len(acme_templates)]
    query_prefix = ["Could you explain: ", "Please tell me: ", "Check this: ", "I need to know: ", ""][i % 5]
    query = f"{query_prefix}{template[0]} (v{i+1})"
    questions.append({
        "id": f"acme_q_{i+1}",
        "query": query,
        "connection_id": "tenant_acme",
        "user_roles": ["LEGAL_DEPT"],
        "expected_contract_id": "acme_nda",
        "expected_section": template[1],
        "expected_clause_type": template[2]
    })

# Omega Services Agreement Questions (50 questions)
omega_templates = [
    ("What is the payment term for Zeta Systems under the contract?", "Section 2", "payment_terms"),
    ("When are invoices due to be paid by Zeta?", "Section 2", "payment_terms"),
    ("Does Omega charge interest on late payments?", "Section 2", "payment_terms"),
    ("What is the late payment interest rate for invoices?", "Section 2", "payment_terms"),
    ("Are prices listed in US Dollars or Euros?", "Section 2", "payment_terms"),
    
    ("How long is the initial term of the Master Services Agreement?", "Section 3", "termination"),
    ("When does the agreement commence?", "Section 3", "termination"),
    ("What is the duration of the Omega agreement's initial term?", "Section 3", "termination"),
    
    ("Does the agreement automatically renew?", "Section 4", "auto_renewal"),
    ("What is the renewal policy of the Omega services agreement?", "Section 4", "auto_renewal"),
    ("How many days notice is required to prevent auto-renewal?", "Section 4", "auto_renewal"),
    ("Under what conditions does the contract renew for another year?", "Section 4", "auto_renewal"),
    
    ("What are the intellectual property indemnification obligations of Omega?", "Section 5", "indemnification"),
    ("Who defends third-party infringement claims under Section 5?", "Section 5", "indemnification"),
    ("Does Zeta need to notify Omega of patent infringement claims?", "Section 5", "indemnification"),
    ("What is Omega's obligation if services infringe a trade secret?", "Section 5", "indemnification"),
    
    ("What is the limitation of liability under the contract?", "Section 6", "limitation_of_liability"),
    ("Does the liability cap apply to breach of confidentiality?", "Section 6", "limitation_of_liability"),
    ("What is the aggregate liability ceiling for Omega and Zeta?", "Section 6", "limitation_of_liability"),
    ("Is indemnification excluded from the limitation of liability?", "Section 6", "limitation_of_liability"),
    ("How is the maximum liability computed under Section 6?", "Section 6", "limitation_of_liability"),
    
    ("What state's governing law applies to the Omega agreement?", "Section 7", "governing_law"),
    ("How are disputes governed in the Omega MSA?", "Section 7", "governing_law"),
    ("Does New York law govern the services agreement?", "Section 7", "governing_law"),
]

# Replicate and vary templates to reach 50
for i in range(50):
    template = omega_templates[i % len(omega_templates)]
    query_prefix = ["Could you explain: ", "Please tell me: ", "Check this: ", "I need to know: ", ""][i % 5]
    query = f"{query_prefix}{template[0]} (v{i+1})"
    questions.append({
        "id": f"omega_q_{i+1}",
        "query": query,
        "connection_id": "tenant_omega",
        "user_roles": ["FINANCE_DEPT", "LEGAL_DEPT"],
        "expected_contract_id": "omega_services_agreement",
        "expected_section": template[1],
        "expected_clause_type": template[2]
    })

# Write to file
with open(Path(__file__).resolve().parent / "golden_test_set.json", "w", encoding="utf-8") as f:
    json.dump(questions, f, indent=2)

print("Generated acme_nda.md, omega_services_agreement.md, and golden_test_set.json successfully.")
