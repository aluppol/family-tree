import { deleteResource, getJson, postForJson, sendJson, treeApiPath } from './client';
import type { AcceptedTreeInvitation, NewTreeInvitation, PageQueryInput, TreeInvitationPage, TreeInvitationPreview, TreeInvitationTokenInput } from './types';

export function fetchTreeInvitationPage(treeId: number, { offset, limit }: PageQueryInput): Promise<TreeInvitationPage> {
  return getJson<TreeInvitationPage>(treeApiPath(treeId, 'invitations/'), { offset, limit });
}

export function inviteRelative(treeId: number): Promise<NewTreeInvitation> {
  return postForJson<NewTreeInvitation>(treeApiPath(treeId, 'invitations/'));
}

export function cancelInvitation(treeId: number, invitationId: number): Promise<void> {
  return deleteResource(treeApiPath(treeId, `invitations/${String(invitationId)}/`));
}

export function lookUpInvitation(token: string): Promise<TreeInvitationPreview> {
  return sendJson<TreeInvitationPreview>('POST', '/api/invitations/lookup/', { token } satisfies TreeInvitationTokenInput);
}

export function acceptInvitation(token: string): Promise<AcceptedTreeInvitation> {
  return sendJson<AcceptedTreeInvitation>('POST', '/api/invitations/acceptance/', { token } satisfies TreeInvitationTokenInput);
}
