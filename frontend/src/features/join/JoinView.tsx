import type { ReactElement, ReactNode } from 'react';
import { errorMessageOf } from '../../api/errorKind';
import type { Refusal, TreeInvitationPreview } from '../../api/types';
import { Button, ButtonAnchor, ButtonLink, EmptyState, ErrorState, InlineError, LoadingState, PageContainer } from '../../design/components';
import { useT } from '../../i18n/languageContext';
import { memberNameOf } from '../../lib/memberNames';
import { refusalText } from '../../lib/refusals';
import { JOIN_PATH, signOutPath, treeHomePath } from '../../routePaths';
import type { TreeInvitationJoin } from './useTreeInvitationJoin';

export interface PreviewedInvitation {
  status: 'joinable' | 'join-failed';
  preview: TreeInvitationPreview;
  join: TreeInvitationJoin;
}

export type JoinEnding = { status: 'no-token' } | { status: 'refused' | 'needs-own-account'; refusal: unknown } | { status: 'session-ended' };

export type JoinInvitation =
  | { status: 'opening' }
  | { status: 'opening-failed'; error: unknown; onRetry: () => void }
  | PreviewedInvitation
  | { status: 'already-member'; preview: TreeInvitationPreview }
  | { status: 'cannot-join'; preview: TreeInvitationPreview; joinRefusal: Refusal }
  | JoinEnding;

export interface JoinViewProps {
  invitation: JoinInvitation;
}

export function JoinView({ invitation }: JoinViewProps): ReactElement {
  return (
    <PageContainer width="narrow">
      <JoinInvitationView invitation={invitation} />
    </PageContainer>
  );
}

function JoinInvitationView({ invitation }: JoinViewProps): ReactElement {
  const t = useT();
  switch (invitation.status) {
    case 'opening':
      return <LoadingState label={t('join.opening')} />;
    case 'opening-failed':
      return <ErrorState error={invitation.error} onRetry={invitation.onRetry} titleLevel={1} />;
    case 'joinable':
    case 'join-failed':
      return <JoinableInvitationView invitation={invitation} />;
    case 'already-member':
      return <AlreadyMemberView preview={invitation.preview} />;
    case 'cannot-join':
      return (
        <InvitationView preview={invitation.preview}>
          <p>{refusalText(invitation.joinRefusal, t)}</p>
        </InvitationView>
      );
    case 'no-token':
    case 'refused':
    case 'needs-own-account':
    case 'session-ended':
      return <JoinEndingView ending={invitation} />;
  }
}

function JoinableInvitationView({ invitation }: { invitation: PreviewedInvitation }): ReactElement {
  const t = useT();
  const joinButton = (
    <Button variant="primary" onClick={invitation.join.onJoin} aria-disabled={invitation.join.isJoining}>
      {invitation.join.isJoining ? t('join.joining') : t('join.join')}
    </Button>
  );
  return (
    <InvitationView preview={invitation.preview} actions={joinButton}>
      <InlineError error={invitation.join.error} />
    </InvitationView>
  );
}

function AlreadyMemberView({ preview }: { preview: TreeInvitationPreview }): ReactElement {
  const t = useT();
  const openTreeLink = (
    <ButtonLink to={treeHomePath(preview.tree_id)} replace variant="primary">
      {t('join.openTree')}
    </ButtonLink>
  );
  return (
    <InvitationView preview={preview} actions={openTreeLink}>
      <p>{t('join.alreadyMember')}</p>
    </InvitationView>
  );
}

function InvitationView({ preview, actions, children }: { preview: TreeInvitationPreview; actions?: ReactNode; children: ReactNode }): ReactElement {
  const t = useT();
  const inviterName = memberNameOf(preview.inviter_full_name, t);
  return (
    <EmptyState icon="people" titleLevel={1} title={t('join.invitedBy', { inviter: inviterName, tree: preview.tree_name })} actions={actions}>
      <p>{t('familyTrees.peopleCount', { count: preview.people_count })}</p>
      {children}
    </EmptyState>
  );
}

function JoinEndingView({ ending }: { ending: JoinEnding }): ReactElement {
  const t = useT();
  switch (ending.status) {
    case 'no-token':
      return (
        <EmptyState titleLevel={1} title={t('join.title')}>
          <p>{t('join.noToken')}</p>
        </EmptyState>
      );
    case 'refused':
      return (
        <EmptyState titleLevel={1} title={t('join.title')}>
          <p>{errorMessageOf(ending.refusal, t)}</p>
        </EmptyState>
      );
    case 'needs-own-account':
      return (
        <EmptyState titleLevel={1} title={t('join.title')} actions={<ButtonAnchor href={signOutPath(JOIN_PATH)} variant="primary">{t('join.signInWithAnotherAccount')}</ButtonAnchor>}>
          <p>{errorMessageOf(ending.refusal, t)}</p>
        </EmptyState>
      );
    case 'session-ended':
      return (
        <EmptyState titleLevel={1} title={t('states.sessionEndedTitle')} actions={<ButtonAnchor href={JOIN_PATH} variant="primary">{t('states.signInAgain')}</ButtonAnchor>}>
          <p>{t('join.sessionEndedMessage')}</p>
        </EmptyState>
      );
  }
}
