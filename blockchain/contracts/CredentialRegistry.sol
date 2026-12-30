// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {AccessControl} from "@openzeppelin/contracts/access/AccessControl.sol";
import {Pausable} from "@openzeppelin/contracts/utils/Pausable.sol";

/// @title CredentialRegistry
/// @notice Registers SHA-256 fingerprints of finalised certificate PDFs and tracks
///         their status. No personal data is stored: only an identifier, a fingerprint,
///         the issuer address, a status and timestamps.
/// @dev    Roles: DEFAULT_ADMIN_ROLE manages issuers and can pause; ISSUER_ROLE can
///         register, revoke and replace. History is never deleted.
contract CredentialRegistry is AccessControl, Pausable {
    bytes32 public constant ISSUER_ROLE = keccak256("ISSUER_ROLE");

    enum Status { None, Valid, Revoked, Replaced }

    struct Record {
        bytes32 fileHash;    // SHA-256 of the finalised PDF (QR included)
        address issuer;      // address that registered the certificate
        Status status;
        uint64 issuedAt;
        uint64 updatedAt;
        bytes32 replacedBy;  // set on the OLD record when it is replaced
        bytes32 replaces;    // set on the NEW record, points back to the old one
    }

    mapping(bytes32 => Record) private _records;

    event CertificateRegistered(bytes32 indexed id, bytes32 fileHash, address indexed issuer);
    event CertificateRevoked(bytes32 indexed id, address indexed by);
    event CertificateReplaced(bytes32 indexed oldId, bytes32 indexed newId, address indexed by);

    error InvalidInput();
    error AlreadyRegistered(bytes32 id);
    error NotRegistered(bytes32 id);
    error NotValid(bytes32 id, Status current);

    constructor(address admin) {
        if (admin == address(0)) revert InvalidInput();
        _grantRole(DEFAULT_ADMIN_ROLE, admin);
    }

    // ---------- administration ----------
    function addIssuer(address issuer) external onlyRole(DEFAULT_ADMIN_ROLE) {
        _grantRole(ISSUER_ROLE, issuer);
    }

    function removeIssuer(address issuer) external onlyRole(DEFAULT_ADMIN_ROLE) {
        _revokeRole(ISSUER_ROLE, issuer);
    }

    function pause() external onlyRole(DEFAULT_ADMIN_ROLE) { _pause(); }
    function unpause() external onlyRole(DEFAULT_ADMIN_ROLE) { _unpause(); }

    // ---------- lifecycle ----------
    function register(bytes32 id, bytes32 fileHash)
        external onlyRole(ISSUER_ROLE) whenNotPaused
    {
        _create(id, fileHash, bytes32(0));
        emit CertificateRegistered(id, fileHash, msg.sender);
    }

    function revoke(bytes32 id) external onlyRole(ISSUER_ROLE) whenNotPaused {
        Record storage r = _records[id];
        if (r.status == Status.None) revert NotRegistered(id);
        if (r.status != Status.Valid) revert NotValid(id, r.status);
        r.status = Status.Revoked;
        r.updatedAt = uint64(block.timestamp);
        emit CertificateRevoked(id, msg.sender);
    }

    function replace(bytes32 oldId, bytes32 newId, bytes32 newFileHash)
        external onlyRole(ISSUER_ROLE) whenNotPaused
    {
        Record storage old = _records[oldId];
        if (old.status == Status.None) revert NotRegistered(oldId);
        if (old.status != Status.Valid) revert NotValid(oldId, old.status);

        _create(newId, newFileHash, oldId);   // reverts if newId already exists
        old.status = Status.Replaced;
        old.replacedBy = newId;
        old.updatedAt = uint64(block.timestamp);

        emit CertificateRegistered(newId, newFileHash, msg.sender);
        emit CertificateReplaced(oldId, newId, msg.sender);
    }

    // ---------- reads (free, no wallet needed) ----------
    function getRecord(bytes32 id) external view returns (Record memory) {
        return _records[id];   // status == None means "never registered"
    }

    function exists(bytes32 id) external view returns (bool) {
        return _records[id].status != Status.None;
    }

    // ---------- internal ----------
    function _create(bytes32 id, bytes32 fileHash, bytes32 replacesId) private {
        if (id == bytes32(0) || fileHash == bytes32(0)) revert InvalidInput();
        if (_records[id].status != Status.None) revert AlreadyRegistered(id);
        uint64 nowTs = uint64(block.timestamp);
        _records[id] = Record({
            fileHash: fileHash,
            issuer: msg.sender,
            status: Status.Valid,
            issuedAt: nowTs,
            updatedAt: nowTs,
            replacedBy: bytes32(0),
            replaces: replacesId
        });
    }
}
