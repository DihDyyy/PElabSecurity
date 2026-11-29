import { afterEach, vi } from 'vitest';
import { cleanup } from '@testing-library/react';
afterEach(cleanup);

// jsdom thiếu API layout này; giữ Recharts thật và cấp kích thước DOM cho test.
class ResizeObserverForTests {
  private elements = new Set<Element>();
  private callback: ResizeObserverCallback;
  constructor(callback: ResizeObserverCallback) { this.callback = callback; }
  observe(element: Element) {
    this.elements.add(element);
    this.callback([{ target: element, contentRect: { width: 1024, height: 300 } } as ResizeObserverEntry], this as unknown as ResizeObserver);
  }
  unobserve(element: Element) { this.elements.delete(element); }
  disconnect() { this.elements.clear(); }
}
vi.stubGlobal('ResizeObserver', ResizeObserverForTests);
