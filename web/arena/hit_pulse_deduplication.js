// A hit is identified by its engine sequence, never by subtitle text.
export class ImpactPulseTracker {
  reset() {
    this.sequence = -1;
    this.legacyActive = false;
  }

  constructor() {
    this.reset();
  }

  consume(pulse) {
    if (!pulse || !(pulse.remaining > 0)) {
      this.legacyActive = false;
      return null;
    }
    if (Number.isSafeInteger(pulse.seq)) {
      if (pulse.seq <= this.sequence) return null;
      this.sequence = pulse.seq;
    } else {
      // Older engine snapshots expose an active timer without event IDs.
      if (this.legacyActive) return null;
      this.legacyActive = true;
    }
    return pulse.kind === "black_flash" ? "black_flash" : "impact";
  }
}
