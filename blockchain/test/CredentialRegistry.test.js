const { expect } = require("chai");
const { ethers } = require("hardhat");
const { loadFixture } = require("@nomicfoundation/hardhat-network-helpers");

const id = (s) => ethers.id(s);                       // bytes32 identifier
const fp = (s) => ethers.sha256(ethers.toUtf8Bytes(s)); // SHA-256 fingerprint like the backend
const S = { None: 0n, Valid: 1n, Revoked: 2n, Replaced: 3n };

describe("CredentialRegistry", () => {
  async function deploy() {
    const [admin, issuer, issuer2, student] = await ethers.getSigners();
    const reg = await (await ethers.getContractFactory("CredentialRegistry")).deploy(admin.address);
    await reg.connect(admin).addIssuer(issuer.address);
    return { reg, admin, issuer, issuer2, student };
  }

  it("registers a certificate and stores only id data, fingerprint, issuer, status", async () => {
    const { reg, issuer } = await loadFixture(deploy);
    await expect(reg.connect(issuer).register(id("cert-1"), fp("pdf-1")))
      .to.emit(reg, "CertificateRegistered").withArgs(id("cert-1"), fp("pdf-1"), issuer.address);
    const r = await reg.getRecord(id("cert-1"));
    expect(r.fileHash).to.equal(fp("pdf-1"));
    expect(r.issuer).to.equal(issuer.address);
    expect(r.status).to.equal(S.Valid);
  });

  it("rejects registration from an address that is not an authorised issuer", async () => {
    const { reg, student } = await loadFixture(deploy);
    await expect(reg.connect(student).register(id("fake"), fp("fake"))).to.be.reverted;
    expect(await reg.exists(id("fake"))).to.equal(false);
  });

  it("prevents duplicate registration of the same identifier", async () => {
    const { reg, issuer } = await loadFixture(deploy);
    await reg.connect(issuer).register(id("c"), fp("a"));
    await expect(reg.connect(issuer).register(id("c"), fp("b")))
      .to.be.revertedWithCustomError(reg, "AlreadyRegistered");
  });

  it("returns status None for an identifier that was never registered", async () => {
    const { reg } = await loadFixture(deploy);
    expect((await reg.getRecord(id("unknown"))).status).to.equal(S.None);
  });

  it("revokes a valid certificate and keeps the record", async () => {
    const { reg, issuer } = await loadFixture(deploy);
    await reg.connect(issuer).register(id("c"), fp("a"));
    await expect(reg.connect(issuer).revoke(id("c"))).to.emit(reg, "CertificateRevoked");
    const r = await reg.getRecord(id("c"));
    expect(r.status).to.equal(S.Revoked);
    expect(r.fileHash).to.equal(fp("a"));
  });

  it("cannot revoke twice or revoke an unknown certificate", async () => {
    const { reg, issuer } = await loadFixture(deploy);
    await reg.connect(issuer).register(id("c"), fp("a"));
    await reg.connect(issuer).revoke(id("c"));
    await expect(reg.connect(issuer).revoke(id("c"))).to.be.revertedWithCustomError(reg, "NotValid");
    await expect(reg.connect(issuer).revoke(id("zzz"))).to.be.revertedWithCustomError(reg, "NotRegistered");
  });

  it("replaces a certificate and links old and new in both directions", async () => {
    const { reg, issuer } = await loadFixture(deploy);
    await reg.connect(issuer).register(id("old"), fp("old"));
    await expect(reg.connect(issuer).replace(id("old"), id("new"), fp("new")))
      .to.emit(reg, "CertificateReplaced").withArgs(id("old"), id("new"), issuer.address);
    const o = await reg.getRecord(id("old"));
    const n = await reg.getRecord(id("new"));
    expect(o.status).to.equal(S.Replaced);
    expect(o.replacedBy).to.equal(id("new"));
    expect(n.status).to.equal(S.Valid);
    expect(n.replaces).to.equal(id("old"));
  });

  it("any authorised issuer can revoke a certificate registered by another issuer", async () => {
    const { reg, admin, issuer, issuer2 } = await loadFixture(deploy);
    await reg.connect(admin).addIssuer(issuer2.address);
    await reg.connect(issuer).register(id("c"), fp("a"));
    await reg.connect(issuer2).revoke(id("c"));
    expect((await reg.getRecord(id("c"))).status).to.equal(S.Revoked);
  });

  it("pause stops issuing and unpause resumes it", async () => {
    const { reg, admin, issuer } = await loadFixture(deploy);
    await reg.connect(admin).pause();
    await expect(reg.connect(issuer).register(id("c"), fp("a"))).to.be.reverted;
    await reg.connect(admin).unpause();
    await reg.connect(issuer).register(id("c"), fp("a"));
    expect(await reg.exists(id("c"))).to.equal(true);
  });

  it("a removed issuer cannot write, but its earlier records stay readable", async () => {
    const { reg, admin, issuer } = await loadFixture(deploy);
    await reg.connect(issuer).register(id("c"), fp("a"));
    await reg.connect(admin).removeIssuer(issuer.address);
    await expect(reg.connect(issuer).register(id("d"), fp("b"))).to.be.reverted;
    const r = await reg.getRecord(id("c"));
    expect(r.issuer).to.equal(issuer.address);
    expect(r.status).to.equal(S.Valid);
  });

  it("only the admin can add or remove issuers and pause", async () => {
    const { reg, issuer, student } = await loadFixture(deploy);
    await expect(reg.connect(student).addIssuer(student.address)).to.be.reverted;
    await expect(reg.connect(issuer).removeIssuer(issuer.address)).to.be.reverted;
    await expect(reg.connect(issuer).pause()).to.be.reverted;
  });
  describe("replacement lifecycle (supervisor feedback)", () => {
    it("original -> correction -> replacement -> revoke the replacement; old record is preserved", async () => {
      const { reg, issuer } = await loadFixture(deploy);
      await reg.connect(issuer).register(id("v1"), fp("pdf-v1"));
      await reg.connect(issuer).replace(id("v1"), id("v2"), fp("pdf-v2"));   // corrected PDF = different hash
      await reg.connect(issuer).revoke(id("v2"));
      const v1 = await reg.getRecord(id("v1"));
      const v2 = await reg.getRecord(id("v2"));
      expect(v1.status).to.equal(S.Replaced);          // original still says Replaced
      expect(v1.fileHash).to.equal(fp("pdf-v1"));      // and keeps its own fingerprint
      expect(v1.replacedBy).to.equal(id("v2"));
      expect(v2.status).to.equal(S.Revoked);           // replacement shows its own current status
      expect(v2.replaces).to.equal(id("v1"));
    });

    it("supports a chain of corrections v1 -> v2 -> v3", async () => {
      const { reg, issuer } = await loadFixture(deploy);
      await reg.connect(issuer).register(id("v1"), fp("1"));
      await reg.connect(issuer).replace(id("v1"), id("v2"), fp("2"));
      await reg.connect(issuer).replace(id("v2"), id("v3"), fp("3"));
      expect((await reg.getRecord(id("v1"))).status).to.equal(S.Replaced);
      expect((await reg.getRecord(id("v2"))).status).to.equal(S.Replaced);
      expect((await reg.getRecord(id("v3"))).status).to.equal(S.Valid);
      expect((await reg.getRecord(id("v3"))).replaces).to.equal(id("v2"));
    });

    it("cannot replace a revoked, already replaced or unknown certificate", async () => {
      const { reg, issuer } = await loadFixture(deploy);
      await reg.connect(issuer).register(id("a"), fp("a"));
      await reg.connect(issuer).revoke(id("a"));
      await expect(reg.connect(issuer).replace(id("a"), id("a2"), fp("a2"))).to.be.revertedWithCustomError(reg, "NotValid");
      await reg.connect(issuer).register(id("b"), fp("b"));
      await reg.connect(issuer).replace(id("b"), id("b2"), fp("b2"));
      await expect(reg.connect(issuer).replace(id("b"), id("b3"), fp("b3"))).to.be.revertedWithCustomError(reg, "NotValid");
      await expect(reg.connect(issuer).replace(id("none"), id("n2"), fp("n2"))).to.be.revertedWithCustomError(reg, "NotRegistered");
    });

    it("cannot reuse an existing id as the replacement, and a failed replace changes nothing", async () => {
      const { reg, issuer } = await loadFixture(deploy);
      await reg.connect(issuer).register(id("old"), fp("old"));
      await reg.connect(issuer).register(id("taken"), fp("taken"));
      await expect(reg.connect(issuer).replace(id("old"), id("taken"), fp("x"))).to.be.revertedWithCustomError(reg, "AlreadyRegistered");
      expect((await reg.getRecord(id("old"))).status).to.equal(S.Valid);     // untouched
    });

    it("rejects an empty id or an empty fingerprint", async () => {
      const { reg, issuer } = await loadFixture(deploy);
      await expect(reg.connect(issuer).register(ethers.ZeroHash, fp("a"))).to.be.revertedWithCustomError(reg, "InvalidInput");
      await expect(reg.connect(issuer).register(id("a"), ethers.ZeroHash)).to.be.revertedWithCustomError(reg, "InvalidInput");
    });

    it("a non-issuer cannot replace or revoke", async () => {
      const { reg, issuer, student } = await loadFixture(deploy);
      await reg.connect(issuer).register(id("a"), fp("a"));
      await expect(reg.connect(student).replace(id("a"), id("b"), fp("b"))).to.be.reverted;
      await expect(reg.connect(student).revoke(id("a"))).to.be.reverted;
    });
  });
});
