import type { ImportReport } from '../../api/types';

export function unlistedSkipCount(report: ImportReport): number {
  return report.skipped_count - report.skipped.length;
}
