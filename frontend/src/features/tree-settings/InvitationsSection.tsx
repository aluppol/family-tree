import type { ReactElement } from 'react';
import type { Refusal, TreeInvitationForViewer } from '../../api/types';
import { Button, CardSection, ErrorState, Icon, LoadingState } from '../../design/components';
import { useT } from '../../i18n/languageContext';
import { memberNameOf } from '../../lib/memberNames';
import type { ListPaging } from '../../lib/paging';
import { refusalText } from '../../lib/refusals';
import { formatTimestampDate } from '../dates/format';
import { LoadMoreButton } from './LoadMoreButton';
import styles from './TreeSettings.module.scss';

export interface FoundInvitations {
  status: 'ready';
  invitations: readonly TreeInvitationForViewer[];
  paging: ListPaging;
  onCancel: (invitation: TreeInvitationForViewer) => void;
}

export type InvitationListing = { status: 'loading' } | { status: 'error'; error: unknown; onRetry: () => void } | FoundInvitations;

export interface InviteChoice {
  invitationRefusal: Refusal | null;
  onInvite: () => void;
}

export interface TreeInvitations {
  listing: InvitationListing;
  invite: InviteChoice | null;
}

export interface InvitationsSectionProps {
  invitations: TreeInvitations;
}

export function InvitationsSection({ invitations }: InvitationsSectionProps): ReactElement {
  const t = useT();
  const invitationRefusal = invitations.invite?.invitationRefusal ?? null;
  return (
    <CardSection title={t('treeSettings.invitationsSection')} actions={<InviteButton invite={invitations.invite} />}>
      {invitationRefusal !== null && <p className={styles.refusal}>{refusalText(invitationRefusal, t)}</p>}
      <InvitationListingView listing={invitations.listing} />
    </CardSection>
  );
}

function InviteButton({ invite }: { invite: InviteChoice | null }): ReactElement | null {
  const t = useT();
  if (invite?.invitationRefusal !== null) {
    return null;
  }
  return (
    <Button variant="primary" onClick={invite.onInvite}>
      <Icon name="plus" />
      {t('treeSettings.invite')}
    </Button>
  );
}

function InvitationListingView({ listing }: { listing: InvitationListing }): ReactElement {
  const t = useT();
  switch (listing.status) {
    case 'loading':
      return <LoadingState label={t('treeSettings.invitationsLoading')} />;
    case 'error':
      return <ErrorState error={listing.error} onRetry={listing.onRetry} />;
    case 'ready':
      return listing.invitations.length === 0 ? <p className={styles.empty}>{t('treeSettings.noInvitations')}</p> : <FoundInvitationsView invitations={listing} />;
  }
}

function FoundInvitationsView({ invitations }: { invitations: FoundInvitations }): ReactElement {
  const t = useT();
  return (
    <>
      <ul className={styles.rows}>
        {invitations.invitations.map((invitation) => (
          <InvitationRow key={invitation.id} invitation={invitation} onCancel={invitations.onCancel} />
        ))}
      </ul>
      <LoadMoreButton paging={invitations.paging} label={t('treeSettings.loadMoreInvitations')} />
    </>
  );
}

function InvitationRow({ invitation, onCancel }: { invitation: TreeInvitationForViewer; onCancel: (invitation: TreeInvitationForViewer) => void }): ReactElement {
  const t = useT();
  const inviterName = memberNameOf(invitation.inviter_full_name, t);
  return (
    <li className={styles.row}>
      <span className={styles.rowName}>{t('treeSettings.invitationBy', { inviter: inviterName })}</span>{' '}
      <span className={styles.rowDetail}>{t('treeSettings.worksUntil', { date: formatTimestampDate(t, invitation.expires_at) })}</span>{' '}
      {invitation.can_be_cancelled && (
        <Button variant="ghost" size="small" className={styles.rowAction} onClick={() => { onCancel(invitation); }}>
          {t('treeSettings.cancelInvitation')} <span className="visually-hidden">{inviterName}</span>
        </Button>
      )}
    </li>
  );
}
