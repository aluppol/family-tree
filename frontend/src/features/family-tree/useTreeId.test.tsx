import { renderHook } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { expect, test, vi } from 'vitest';
import { useTreeId } from './useTreeId';

test('a component outside the family tree addresses gets no made-up tree id', () => {
  vi.spyOn(console, 'error').mockImplementation(vi.fn());
  expect(() => renderHook(() => useTreeId(), { wrapper: MemoryRouter })).toThrow('useTreeId() runs only on the pages under /trees/:treeId.');
});
