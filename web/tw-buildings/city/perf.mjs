// A city measurement window must not inherit delayed GPU timer results from warmup.
import { FramePerf } from '../finish/perf.mjs';

export class CityFramePerf extends FramePerf {
  reset() {
    // FramePerf only puts ended queries in pending. Dropping them here is safe
    // between synchronous draws, including when results aren't available yet.
    for (const query of this.pending) this.gl.deleteQuery(query);
    this.pending.length = 0;
    super.reset();
  }
}
