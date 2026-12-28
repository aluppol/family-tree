import { deleteResource, getJson, sendJson, treeApiPath } from './client';
import type {
  NewPersonLinkInput,
  NewPersonPartnershipInput,
  ParentLink,
  ParentLinkInput,
  ParentLinkKind,
  Partnership,
  PartnershipInput,
  PartnershipTerms,
  Person,
  PersonSummary,
} from './types';

export interface CandidateSearch {
  personId: number;
  search: string;
}

export interface NewRelativeRequest {
  personId: number;
}

export type NewPersonLinkRequest = NewRelativeRequest & NewPersonLinkInput;

export type NewPersonPartnershipRequest = NewRelativeRequest & NewPersonPartnershipInput;

type NewRelativeList = 'parents' | 'children' | 'spouses';

export interface ParentLinkKindChange {
  linkId: number;
  kind: ParentLinkKind;
}

export interface PartnershipTermsChange {
  partnershipId: number;
  terms: PartnershipTerms;
}

export function fetchParentCandidates(treeId: number, { personId, search }: CandidateSearch): Promise<PersonSummary[]> {
  return getJson<PersonSummary[]>(candidatesPath(treeId, personId, 'parent-candidates'), { search });
}

export function fetchChildCandidates(treeId: number, { personId, search }: CandidateSearch): Promise<PersonSummary[]> {
  return getJson<PersonSummary[]>(candidatesPath(treeId, personId, 'child-candidates'), { search });
}

export function fetchPartnerCandidates(treeId: number, { personId, search }: CandidateSearch): Promise<PersonSummary[]> {
  return getJson<PersonSummary[]>(candidatesPath(treeId, personId, 'partner-candidates'), { search });
}

export function createParentLink(treeId: number, input: ParentLinkInput): Promise<ParentLink> {
  return sendJson<ParentLink>('POST', treeApiPath(treeId, 'parent-links/'), input);
}

export function changeParentLinkKind(treeId: number, { linkId, kind }: ParentLinkKindChange): Promise<ParentLink> {
  return sendJson<ParentLink>('PUT', parentLinkPath(treeId, linkId), { kind });
}

export function removeParentLink(treeId: number, linkId: number): Promise<void> {
  return deleteResource(parentLinkPath(treeId, linkId));
}

export function createPartnership(treeId: number, input: PartnershipInput): Promise<Partnership> {
  return sendJson<Partnership>('POST', treeApiPath(treeId, 'partnerships/'), input);
}

export function changePartnershipTerms(treeId: number, { partnershipId, terms }: PartnershipTermsChange): Promise<Partnership> {
  return sendJson<Partnership>('PUT', partnershipPath(treeId, partnershipId), { terms });
}

export function removePartnership(treeId: number, partnershipId: number): Promise<void> {
  return deleteResource(partnershipPath(treeId, partnershipId));
}

export function createNewParent(treeId: number, { personId, ...input }: NewPersonLinkRequest): Promise<Person> {
  return sendJson<Person>('POST', newRelativesPath(treeId, personId, 'parents'), input);
}

export function createNewChild(treeId: number, { personId, ...input }: NewPersonLinkRequest): Promise<Person> {
  return sendJson<Person>('POST', newRelativesPath(treeId, personId, 'children'), input);
}

export function createNewSpouse(treeId: number, { personId, ...input }: NewPersonPartnershipRequest): Promise<Person> {
  return sendJson<Person>('POST', newRelativesPath(treeId, personId, 'spouses'), input);
}

function candidatesPath(treeId: number, personId: number, candidateList: string): string {
  return treeApiPath(treeId, `people/${String(personId)}/${candidateList}/`);
}

function newRelativesPath(treeId: number, personId: number, relatives: NewRelativeList): string {
  return treeApiPath(treeId, `people/${String(personId)}/${relatives}/`);
}

function parentLinkPath(treeId: number, linkId: number): string {
  return treeApiPath(treeId, `parent-links/${String(linkId)}/`);
}

function partnershipPath(treeId: number, partnershipId: number): string {
  return treeApiPath(treeId, `partnerships/${String(partnershipId)}/`);
}
