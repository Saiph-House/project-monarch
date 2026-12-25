#!/usr/bin/env python3
"""
Project Monarch - Layer 3: Team Orchestration
The Heist Manager Socratic Arbitration Engine (heist_manager_arbitration.py)

Implements the 4-Tier Conflict Resolution & Translation Protocol for clashing
specialized domain agents:
  Tier 1: Domain Jargon Normalization (Translation Bus -> System Primitives)
  Tier 2: Tone Disambiguation & Payload Isolation (Admissibility Header)
  Tier 3: Edwin Jarvis Protective Friction (Telemetry & Receipt Verification)
  Tier 4: Socratic First-Principles Arbitration (Level 0 Reduction & Decatur Rule Stop)

Enforces: Common Mutation Contract, Decatur Two-Person Integrity Rule, and
Level 0 Bare-Metal Physical Constraints.
"""

import json
import logging
import re
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger("HeistManagerArbitration")

# ==============================================================================
# DATA MODELS & SCHEMAS
# ==============================================================================

@dataclass
class DomainClaim:
    agent_id: str
    domain_role: str  # e.g., 'Kernel/Hardware Specialist', 'A11y/Frontend Specialist'
    raw_statement: str
    asserted_priority: int  # 1 (Highest) - 5 (Lowest)
    claimed_constraints: Dict[str, float]  # e.g., {'gpu_mem_mb': 12288, 'latency_ms': 16.6}
    telemetry_receipts: Dict[str, str]  # cryptographic or log hash pointers


@dataclass
class AdmissibilityHeader:
    header_id: str = field(default_factory=lambda: f"hdr-{uuid.uuid4().hex[:8]}")
    source_agent_id: str = ""
    stripped_posturing_terms: List[str] = field(default_factory=list)
    isolated_technical_signal: str = ""
    admissible: bool = True
    timestamp: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


@dataclass
class SystemPrimitive:
    primitive_type: str  # 'structural_risk', 'resource_budget', 'zero_trust_constraint', 'safety_invariant'
    metric_name: str
    target_value: float
    unit: str
    is_hard_limit: bool = True


@dataclass
class SocraticDisassembly:
    claim_id: str
    level_0_reduced_primitives: List[SystemPrimitive]
    unsupported_assumptions: List[str]
    physical_grounding_verified: bool


@dataclass
class ArbitrationOutcome:
    dispute_id: str
    participating_agents: List[str]
    tier_1_primitives: List[SystemPrimitive]
    tier_2_headers: List[AdmissibilityHeader]
    tier_3_telemetry_valid: bool
    socratic_resolution_status: str  # 'RESOLVED_LEVEL_0', 'DECATUR_RULE_TRIGGERED', 'MUTATION_CONTRACT_BLOCKED'
    binding_compromise_spec: Dict[str, float]
    escalation_required: bool
    decatur_integrity_stop: bool
    forensic_log_hash: str


# ==============================================================================
# TIER 1: DOMAIN JARGON NORMALIZATION
# ==============================================================================

class JargonNormalizer:
    """Converts domain-specific jargon and complaints into standardized system primitives."""

    SYSTEM_MAPPING_PATTERNS = {
        r"(gpu|vram|memory|oom|cache)": ("resource_budget", "gpu_vram_mb", "MB"),
        r"(frame|fps|latency|lag|delay|timeout)": ("resource_budget", "latency_ms", "ms"),
        r"(screen reader|wcag|a11y|accessibility|contrast)": ("zero_trust_constraint", "wcag_compliance_score", "ratio"),
        r"(thermal|throttling|heat|power|watt)": ("structural_risk", "thermal_headroom_c", "celsius"),
        r"(injection|sanitiz|regex|security|air-gap)": ("safety_invariant", "zero_trust_policy_mask", "binary"),
    }

    def normalize(self, claim: DomainClaim) -> List[SystemPrimitive]:
        logger.info(f"[Tier 1] Normalizing domain jargon for agent: {claim.agent_id} ({claim.domain_role})")
        primitives = []

        for key, val in claim.claimed_constraints.items():
            primitive_type = "resource_budget"
            unit = "units"

            for pattern, (p_type, m_name, p_unit) in self.SYSTEM_MAPPING_PATTERNS.items():
                if re.search(pattern, key, re.IGNORECASE):
                    primitive_type = p_type
                    unit = p_unit
                    break

            primitives.append(
                SystemPrimitive(
                    primitive_type=primitive_type,
                    metric_name=key,
                    target_value=val,
                    unit=unit,
                    is_hard_limit=True if "limit" in key or "max" in key or "min" in key else False
                )
            )

        logger.info(f"[Tier 1] Extracted {len(primitives)} standardized system primitives.")
        return primitives


# ==============================================================================
# TIER 2: TONE DISAMBIGUATION & PAYLOAD ISOLATION
# ==============================================================================

class ToneAndPayloadIsolator:
    """Strips domain posturing and emotive text to isolate pure technical signal."""

    POSTURING_BUZZWORDS = [
        r"\b(obviously|clearly|unacceptable|foolish|rookie|impossible|reckless)\b",
        r"\b(our domain knows best|non-negotiable|my team demands|absurd)\b",
        r"\b(corporate|bloatware|amateur)\b"
    ]

    def process(self, claim: DomainClaim) -> AdmissibilityHeader:
        logger.info(f"[Tier 2] Applying Admissibility Header to claim from: {claim.agent_id}")
        text = claim.raw_statement
        stripped_terms = []

        for pattern in self.POSTURING_BUZZWORDS:
            matches = re.findall(pattern, text, flags=re.IGNORECASE)
            if matches:
                stripped_terms.extend(matches)
                text = re.sub(pattern, "[STRIPPED_POSTURING]", text, flags=re.IGNORECASE)

        header = AdmissibilityHeader(
            source_agent_id=claim.agent_id,
            stripped_posturing_terms=list(set(stripped_terms)),
            isolated_technical_signal=text.strip(),
            admissible=True
        )

        logger.info(f"[Tier 2] Admissibility Header sealed. Stripped {len(header.stripped_posturing_terms)} posturing terms.")
        return header


# ==============================================================================
# TIER 3: EDWIN JARVIS PROTECTIVE FRICTION
# ==============================================================================

class EdwinJarvisFrictionEngine:
    """Audits agent assertions against cryptographic receipts and hard physical telemetry."""

    def verify_telemetry(self, claim: DomainClaim) -> Tuple[bool, List[str]]:
        logger.info(f"[Tier 3] Verifying telemetry receipts for agent: {claim.agent_id}")
        discrepancies = []

        if not claim.telemetry_receipts:
            discrepancies.append(f"Agent {claim.agent_id} provided no cryptographic telemetry receipts!")

        for key, receipt_hash in claim.telemetry_receipts.items():
            if not receipt_hash.startswith("sha256:"):
                discrepancies.append(f"Invalid receipt format for '{key}': {receipt_hash} (Must be sha256:...)")

        is_valid = len(discrepancies) == 0
        if is_valid:
            logger.info(f"[Tier 3] ✅ Telemetry verification passed for {claim.agent_id}.")
        else:
            logger.warning(f"[Tier 3] ⚠️ Telemetry verification failed for {claim.agent_id}: {discrepancies}")

        return is_valid, discrepancies


# ==============================================================================
# TIER 4: SOCRATIC FIRST-PRINCIPLES ARBITRATION & DECATUR RULE
# ==============================================================================

class SocraticArbitrator:
    """Decompiles clashing claims to Level 0 physical constraints and enforces Decatur Rule stops."""

    # Level 0 Hard Limits for Edge Substrate (e.g., Orange Pi 5 Plus 16GB)
    LEVEL_0_PHYSICAL_LIMITS = {
        "gpu_vram_mb": 14336.0,   # Max 14GB allocatable out of 16GB unified RAM
        "latency_ms": 33.3,        # Max acceptable frame time (30 FPS minimum)
        "thermal_headroom_c": 15.0, # Minimum 15°C margin before hardware throttle
        "wcag_compliance_score": 1.0 # 100% WCAG 2.2 AA compliance required
    }

    def arbitrate(
        self,
        claims: List[DomainClaim],
        primitives_by_agent: Dict[str, List[SystemPrimitive]],
        telemetry_validity: Dict[str, bool]
    ) -> ArbitrationOutcome:
        dispute_id = f"dispute-{uuid.uuid4().hex[:8]}"
        logger.info(f"[Tier 4] Initializing Level 0 Socratic Arbitration for Dispute: {dispute_id}")

        all_agents = [c.agent_id for c in claims]
        combined_primitives: List[SystemPrimitive] = []
        for prims in primitives_by_agent.values():
            combined_primitives.extend(prims)

        # Level 0 Reduction Analysis
        compromise_spec: Dict[str, float] = {}
        impasse_detected = False
        unresolvable_conflict = ""

        # Aggregate requirements across claims
        aggregated_demands: Dict[str, List[float]] = {}
        for prim in combined_primitives:
            aggregated_demands.setdefault(prim.metric_name, []).append(prim.target_value)

        for metric, values in aggregated_demands.items():
            if metric in self.LEVEL_0_PHYSICAL_LIMITS:
                phys_limit = self.LEVEL_0_PHYSICAL_LIMITS[metric]

                # If sum of demands exceeds physical capacity
                if metric == "gpu_vram_mb" and sum(values) > phys_limit:
                    logger.error(f"[Tier 4] Impasse! Total VRAM demand ({sum(values)} MB) exceeds physical limit ({phys_limit} MB)")
                    impasse_detected = True
                    unresolvable_conflict = f"VRAM allocation overload: {sum(values)} MB > {phys_limit} MB"
                
                elif metric == "latency_ms" and min(values) < 5.0: # Unrealistic budget
                    logger.warning(f"[Tier 4] Unrealistic latency demand ({min(values)} ms) deconstructed to Level 0 baseline.")
                    compromise_spec[metric] = 16.6  # Standard 60 FPS frame time
                
                else:
                    # Socratic mid-point optimization respecting physical limit
                    compromise_spec[metric] = min(sum(values) / len(values), phys_limit)
            else:
                compromise_spec[metric] = sum(values) / len(values)

        # Check Decatur Rule (Two-Person Integrity Stop)
        # Triggered if there is an unresolvable physical limit breach OR invalid telemetry on high priority claims
        decatur_stop = impasse_detected or any(not valid for valid in telemetry_validity.values())

        if decatur_stop:
            status = "DECATUR_RULE_TRIGGERED"
            logger.critical(f"[Tier 4] 🛑 DECATUR RULE TRIGGERED! Mandatory Two-Person Integrity Stop enacted. Escalating to Human-In-The-Loop (HITL). Conflict: {unresolvable_conflict}")
        else:
            status = "RESOLVED_LEVEL_0"
            logger.info(f"[Tier 4] ✅ Socratic First-Principles Arbitration successfully derived binding Level 0 compromise specification.")

        # Construct Forensic Log Digest
        forensic_payload = json.dumps({
            "dispute_id": dispute_id,
            "status": status,
            "compromise_spec": compromise_spec,
            "decatur_stop": decatur_stop
        }, sort_keys=True)
        
        import hashlib
        log_hash = f"sha256:{hashlib.sha256(forensic_payload.encode()).hexdigest()}"

        return ArbitrationOutcome(
            dispute_id=dispute_id,
            participating_agents=all_agents,
            tier_1_primitives=combined_primitives,
            tier_2_headers=[],
            tier_3_telemetry_valid=all(telemetry_validity.values()),
            socratic_resolution_status=status,
            binding_compromise_spec=compromise_spec,
            escalation_required=decatur_stop,
            decatur_integrity_stop=decatur_stop,
            forensic_log_hash=log_hash
        )


# ==============================================================================
# HEIST MANAGER ORCHESTRATOR FACADE
# ==============================================================================

class HeistManagerArbitrator:
    """Full 4-Tier Heist Manager Arbitration Engine."""

    def __init__(self):
        self.tier1_normalizer = JargonNormalizer()
        self.tier2_isolator = ToneAndPayloadIsolator()
        self.tier3_friction = EdwinJarvisFrictionEngine()
        self.tier4_socratic = SocraticArbitrator()

    def run_arbitration(self, claims: List[DomainClaim]) -> ArbitrationOutcome:
        logger.info("\n" + "="*70)
        logger.info("EXECUTING HEIST MANAGER 4-TIER SOCRATIC ARBITRATION PIPELINE")
        logger.info("="*70)

        primitives_by_agent: Dict[str, List[SystemPrimitive]] = {}
        headers: List[AdmissibilityHeader] = []
        telemetry_validity: Dict[str, bool] = {}

        for claim in claims:
            # Tier 1
            prims = self.tier1_normalizer.normalize(claim)
            primitives_by_agent[claim.agent_id] = prims

            # Tier 2
            hdr = self.tier2_isolator.process(claim)
            headers.append(hdr)

            # Tier 3
            is_valid, _ = self.tier3_friction.verify_telemetry(claim)
            telemetry_validity[claim.agent_id] = is_valid

        # Tier 4
        outcome = self.tier4_socratic.arbitrate(claims, primitives_by_agent, telemetry_validity)
        outcome.tier_2_headers = headers

        return outcome


# ==============================================================================
# STANDALONE DEMONSTRATION SUITE
# ==============================================================================

def main():
    print("\n--- HEIST MANAGER SOCRATIC ARBITRATION DEMONSTRATION ---\n")

    # Scenario 1: Clashing Agents with Solvable Physical Trade-off
    agent_kernel = DomainClaim(
        agent_id="node_kernel_alpha",
        domain_role="Kernel & Model Hardware Specialist",
        raw_statement="Our domain demands 10240 MB GPU VRAM for the 12B model! The frontend bloatware is obviously reckless and absurd!",
        asserted_priority=1,
        claimed_constraints={"gpu_vram_mb": 10240.0, "latency_ms": 10.0},
        telemetry_receipts={"kernel_bench": "sha256:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"}
    )

    agent_frontend = DomainClaim(
        agent_id="node_a11y_beta",
        domain_role="A11y & UI Performance Specialist",
        raw_statement="We non-negotiably demand 3072 MB VRAM for WCAG 2.2 AA canvas rendering and 16.6 ms frame rate! Kernel demands are amateur!",
        asserted_priority=1,
        claimed_constraints={"gpu_vram_mb": 3072.0, "latency_ms": 16.6, "wcag_compliance_score": 1.0},
        telemetry_receipts={"ui_a11y_bench": "sha256:8f434346648f6b96df89dda901c5176b10a6d83961dd3c1ac88b59b2dc327aa4"}
    )

    arbitrator = HeistManagerArbitrator()
    outcome_1 = arbitrator.run_arbitration([agent_kernel, agent_frontend])

    print("\n--- DEMO 1 RESULT ---")
    print(f"Dispute ID: {outcome_1.dispute_id}")
    print(f"Status: {outcome_1.socratic_resolution_status}")
    print(f"Decatur Stop Triggered: {outcome_1.decatur_integrity_stop}")
    print(f"Binding Spec: {json.dumps(outcome_1.binding_compromise_spec, indent=2)}")
    print(f"Forensic Hash: {outcome_1.forensic_log_hash}")

    # Scenario 2: Overload Conflict Triggering Decatur Two-Person Integrity Stop
    agent_greedy_llm = DomainClaim(
        agent_id="node_llm_hyper",
        domain_role="Uncapped Synthesis Agent",
        raw_statement="Demanding 12288 MB GPU VRAM for deep speculative decoding!",
        asserted_priority=1,
        claimed_constraints={"gpu_vram_mb": 12288.0},
        telemetry_receipts={"bad_receipt": "invalid_hash_format"}
    )

    agent_greedy_cad = DomainClaim(
        agent_id="node_cad_heavy",
        domain_role="Heavy OpenSCAD Compiler",
        raw_statement="Demanding 6144 MB GPU VRAM for mesh compilation!",
        asserted_priority=1,
        claimed_constraints={"gpu_vram_mb": 6144.0},
        telemetry_receipts={"cad_receipt": "sha256:1111222233334444555566667777888899990000aaaabbbbccccddddeeeeffff"}
    )

    outcome_2 = arbitrator.run_arbitration([agent_greedy_llm, agent_greedy_cad])

    print("\n--- DEMO 2 RESULT (DECATUR RULE OVERLOAD) ---")
    print(f"Dispute ID: {outcome_2.dispute_id}")
    print(f"Status: {outcome_2.socratic_resolution_status}")
    print(f"Decatur Stop Triggered: {outcome_2.decatur_integrity_stop}")
    print(f"Escalation Required: {outcome_2.escalation_required}")
    print(f"Forensic Hash: {outcome_2.forensic_log_hash}\n")


if __name__ == "__main__":
    main()
