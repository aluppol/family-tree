import type { ReactElement } from 'react';
import type { FamilyTreeOverview, TreeInvitationForViewer, TreeMembershipForViewer } from '../../api/types';
import { CancelInvitationDialog } from './CancelInvitationDialog';
import { DeleteFamilyTreeDialog } from './DeleteFamilyTreeDialog';
import { HandOverDialog } from './HandOverDialog';
import { InviteRelativeDialog } from './InviteRelativeDialog';
import { LeaveFamilyTreeDialog } from './LeaveFamilyTreeDialog';
import { RemoveMemberDialog } from './RemoveMemberDialog';

export type SettingsDialog =
  | { type: 'none' }
  | { type: 'inviting' }
  | { type: 'removing'; membership: TreeMembershipForViewer }
  | { type: 'cancelling'; invitation: TreeInvitationForViewer }
  | { type: 'leaving' }
  | { type: 'handing-over'; otherMemberships: readonly TreeMembershipForViewer[] }
  | { type: 'deleting' };

export const NO_SETTINGS_DIALOG: SettingsDialog = { type: 'none' };

export interface TreeSettingsDialogProps {
  dialog: SettingsDialog;
  familyTreeOverview: FamilyTreeOverview;
  onClose: () => void;
}

export function TreeSettingsDialog({ dialog, familyTreeOverview, onClose }: TreeSettingsDialogProps): ReactElement | null {
  switch (dialog.type) {
    case 'none':
      return null;
    case 'inviting':
      return <InviteRelativeDialog familyTreeOverview={familyTreeOverview} onClose={onClose} />;
    case 'removing':
      return <RemoveMemberDialog familyTreeOverview={familyTreeOverview} membership={dialog.membership} onClose={onClose} />;
    case 'cancelling':
      return <CancelInvitationDialog familyTreeOverview={familyTreeOverview} invitation={dialog.invitation} onClose={onClose} />;
    case 'leaving':
      return <LeaveFamilyTreeDialog familyTreeOverview={familyTreeOverview} onClose={onClose} />;
    case 'handing-over':
      return <HandOverDialog familyTreeOverview={familyTreeOverview} otherMemberships={dialog.otherMemberships} onClose={onClose} />;
    case 'deleting':
      return <DeleteFamilyTreeDialog familyTreeOverview={familyTreeOverview} onClose={onClose} />;
  }
}
