import { describe, it, expect } from 'vitest';
import { queryClient } from '../lib/queryClient';

describe('queryClient', () => {
  it('enables refetchOnWindowFocus and sets retry to 1', () => {
    const defaults = queryClient.getDefaultOptions().queries;
    expect(defaults?.refetchOnWindowFocus).toBe(true);
    expect(defaults?.retry).toBe(1);
  });
});
