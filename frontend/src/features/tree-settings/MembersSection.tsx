import type { ReactElement } from 'react';
import type { TreeMembershipForViewer } from '../../api/types';
import { Badge, Button, CardSection, ErrorState, LoadingState } from '../../design/components';
import { useT } from '../../i18n/languageContext';
import { memberNameOf } from '../../lib/memberNames';
import { isViewerMembership } from '../../lib/memberships';
import type { ListPaging } from '../../lib/paging';
import { formatTimestampDate } from '../dates/format';
import { LoadMoreButton } from './LoadMoreButton';
import styles from './TreeSettings.module.scss';

export interface FoundMembers {
  status: 'ready';
  memberships: readonly TreeMembershipForViewer[];
  viewerMemberId: number;
  paging: ListPaging;
  onRemove: (membership: TreeMembershipForViewer) => void;
}

export type MemberListing = { status: 'loading' } | { status: 'error'; error: unknown; onRetry: () => void } | FoundMembers;

export interface MembersSectionProps {
  members: MemberListing;
}

export function MembersSection({ members }: MembersSectionProps): ReactElement {
  const t = useT();
  return (
    <CardSection title={t('treeSettings.membersSection')}>
      <MemberListingView members={members} />
    </CardSection>
  );
}

function MemberListingView({ members }: MembersSectionProps): ReactElement {
  const t = useT();
  switch (members.status) {
    case 'loading':
      return <LoadingState label={t('treeSettings.membersLoading')} />;
    case 'error':
      return <ErrorState error={members.error} onRetry={members.onRetry} />;
    case 'ready':
      return <FoundMembersView members={members} />;
  }
}

function FoundMembersView({ members }: { members: FoundMembers }): ReactElement {
  const t = useT();
  return (
    <>
      <ul className={styles.rows}>
        {members.memberships.map((membership) => (
          <MemberRow key={membership.member_id} membership={membership} isViewer={isViewerMembership(membership, members.viewerMemberId)} onRemove={members.onRemove} />
        ))}
      </ul>
      <LoadMoreButton paging={members.paging} label={t('treeSettings.loadMoreMembers')} />
    </>
  );
}

interface MemberRowProps {
  membership: TreeMembershipForViewer;
  isViewer: boolean;
  onRemove: (membership: TreeMembershipForViewer) => void;
}

function MemberRow({ membership, isViewer, onRemove }: MemberRowProps): ReactElement {
  const t = useT();
  const memberName = memberNameOf(membership.full_name, t);
  return (
    <li className={styles.row}>
      <span className={styles.rowName}>{memberName}</span> {isViewer && <Badge tone="accent">{t('treeSettings.you')}</Badge>}{' '}
      <span className={styles.rowDetail}>{t('treeSettings.joinedOn', { date: formatTimestampDate(t, membership.joined_at) })}</span>{' '}
      {membership.can_be_removed && (
        <Button variant="ghost" size="small" className={styles.rowAction} onClick={() => { onRemove(membership); }}>
          {t('common.remove')} <span className="visually-hidden">{memberName}</span>
        </Button>
      )}
    </li>
  );
}
