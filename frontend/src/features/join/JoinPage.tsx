import type { ReactElement } from 'react';
import { useT } from '../../i18n/languageContext';
import { useDocumentTitle } from '../shell/useDocumentTitle';
import { JoinView } from './JoinView';
import { joinInvitationOf } from './joinInvitation';
import { useTreeInvitationPreview } from './joinQueries';
import { useJoinToken, useJoinTokenClearedOnceTheJoinEnds } from './useJoinToken';
import { useTreeInvitationJoin } from './useTreeInvitationJoin';

export function JoinPage(): ReactElement {
  const t = useT();
  useDocumentTitle(t('join.title'));
  const joinToken = useJoinToken();
  return joinToken === null ? <JoinView invitation={{ status: 'no-token' }} /> : <JoinWithToken joinToken={joinToken} />;
}

function JoinWithToken({ joinToken }: { joinToken: string }): ReactElement {
  const treeInvitationPreview = useTreeInvitationPreview(joinToken);
  const treeInvitationJoin = useTreeInvitationJoin(joinToken);
  const joinInvitation = joinInvitationOf(treeInvitationPreview, treeInvitationJoin);
  useJoinTokenClearedOnceTheJoinEnds(joinInvitation);
  return <JoinView invitation={joinInvitation} />;
}
