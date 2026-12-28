import type { InfiniteData, UseInfiniteQueryResult } from '@tanstack/react-query';
import { type ReactElement, useState } from 'react';
import type { FamilyTreeOverview, TreeInvitationPage, TreeMembershipOverview } from '../../api/types';
import { LoadingState } from '../../design/components';
import { useT } from '../../i18n/languageContext';
import { isViewerMembership } from '../../lib/memberships';
import { listPagingOf } from '../../lib/paging';
import { useFamilyTreeOverview } from '../family-tree/familyTreeQueries';
import { useTreeId } from '../family-tree/useTreeId';
import { PageError } from '../shell/PageStates';
import { useDocumentTitle } from '../shell/useDocumentTitle';
import type { InvitationListing, InviteChoice } from './InvitationsSection';
import type { LeavingChoices } from './LeavingSection';
import type { MemberListing } from './MembersSection';
import { SandboxSettingsView } from './SandboxSettingsView';
import { NO_SETTINGS_DIALOG, type SettingsDialog, TreeSettingsDialog } from './TreeSettingsDialog';
import { TreeSettingsView } from './TreeSettingsView';
import { useTreeInvitationPages } from './treeInvitationQueries';
import { useTreeMembershipPages } from './treeMembershipQueries';
import { useFamilyTreeRename } from './useFamilyTreeRename';

type MembershipPages = UseInfiniteQueryResult<InfiniteData<TreeMembershipOverview, number>>;

type InvitationPages = UseInfiniteQueryResult<InfiniteData<TreeInvitationPage, number>>;

type OpenDialog = (dialog: SettingsDialog) => void;

export function TreeSettingsPage(): ReactElement {
  const t = useT();
  useDocumentTitle(t('treeSettings.title'));
  const treeId = useTreeId();
  const familyTreeOverview = useFamilyTreeOverview(treeId);
  if (familyTreeOverview.isPending) {
    return <LoadingState label={t('treeSettings.loading')} />;
  }
  if (familyTreeOverview.isError) {
    return <PageError error={familyTreeOverview.error} onRetry={familyTreeOverview.refetch} />;
  }
  return familyTreeOverview.data.is_sandbox ? <SandboxSettings familyTreeOverview={familyTreeOverview.data} /> : <MemberTreeSettings familyTreeOverview={familyTreeOverview.data} />;
}

function SandboxSettings({ familyTreeOverview }: { familyTreeOverview: FamilyTreeOverview }): ReactElement {
  const familyTreeRename = useFamilyTreeRename(familyTreeOverview);
  return <SandboxSettingsView name={familyTreeRename} />;
}

function MemberTreeSettings({ familyTreeOverview }: { familyTreeOverview: FamilyTreeOverview }): ReactElement {
  const familyTreeRename = useFamilyTreeRename(familyTreeOverview);
  const membershipPages = useTreeMembershipPages(familyTreeOverview.id);
  const invitationPages = useTreeInvitationPages(familyTreeOverview.id);
  const [dialog, setDialog] = useState<SettingsDialog>(NO_SETTINGS_DIALOG);
  const membershipOverview = membershipOverviewOf(membershipPages.data);
  return (
    <>
      <TreeSettingsView
        name={familyTreeRename}
        members={memberListingOf(membershipPages, membershipOverview, setDialog)}
        invitations={{ listing: invitationListingOf(invitationPages, setDialog), invite: inviteChoiceOf(membershipOverview, setDialog) }}
        actions={leavingChoicesOf(membershipOverview, setDialog)}
      />
      <TreeSettingsDialog dialog={dialog} familyTreeOverview={familyTreeOverview} onClose={() => { setDialog(NO_SETTINGS_DIALOG); }} />
    </>
  );
}

function membershipOverviewOf(membershipPages: InfiniteData<TreeMembershipOverview, number> | undefined): TreeMembershipOverview | null {
  if (membershipPages === undefined) {
    return null;
  }
  const [firstPage] = membershipPages.pages;
  return firstPage === undefined ? null : { ...firstPage, results: membershipPages.pages.flatMap((page) => page.results) };
}

function memberListingOf(membershipPages: MembershipPages, membershipOverview: TreeMembershipOverview | null, openDialog: OpenDialog): MemberListing {
  if (membershipPages.isError) {
    return { status: 'error', error: membershipPages.error, onRetry: () => void membershipPages.refetch() };
  }
  if (membershipOverview === null) {
    return { status: 'loading' };
  }
  return {
    status: 'ready',
    memberships: membershipOverview.results,
    viewerMemberId: membershipOverview.viewer_member_id,
    paging: listPagingOf(membershipPages),
    onRemove: (membership) => { openDialog({ type: 'removing', membership }); },
  };
}

function invitationListingOf(invitationPages: InvitationPages, openDialog: OpenDialog): InvitationListing {
  if (invitationPages.isPending) {
    return { status: 'loading' };
  }
  if (invitationPages.isError) {
    return { status: 'error', error: invitationPages.error, onRetry: () => void invitationPages.refetch() };
  }
  return {
    status: 'ready',
    invitations: invitationPages.data.pages.flatMap((page) => page.results),
    paging: listPagingOf(invitationPages),
    onCancel: (invitation) => { openDialog({ type: 'cancelling', invitation }); },
  };
}

function inviteChoiceOf(membershipOverview: TreeMembershipOverview | null, openDialog: OpenDialog): InviteChoice | null {
  if (membershipOverview === null) {
    return null;
  }
  return { invitationRefusal: membershipOverview.invitation_refusal, onInvite: () => { openDialog({ type: 'inviting' }); } };
}

function leavingChoicesOf(membershipOverview: TreeMembershipOverview | null, openDialog: OpenDialog): LeavingChoices | null {
  if (membershipOverview === null) {
    return null;
  }
  const otherMemberships = membershipOverview.results.filter((membership) => !isViewerMembership(membership, membershipOverview.viewer_member_id));
  return {
    canLeave: membershipOverview.can_leave,
    canHandOver: membershipOverview.can_hand_over,
    canDelete: membershipOverview.can_delete,
    onLeave: () => { openDialog({ type: 'leaving' }); },
    onHandOver: () => { openDialog({ type: 'handing-over', otherMemberships }); },
    onDelete: () => { openDialog({ type: 'deleting' }); },
  };
}
