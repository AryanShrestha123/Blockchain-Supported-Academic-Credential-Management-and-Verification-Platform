// Local demo of the prototype's core flow, no network needed:
//   npx hardhat run scripts/demo.js
// issue -> verify (Valid) -> revoke -> verify (Revoked) -> check a tampered file (Mismatched)
const { ethers } = require("hardhat");

const STATUS = ["None", "Valid", "Revoked", "Replaced"];
async function verify(reg, certId, uploadedBytes) {
  const rec = await reg.getRecord(certId);
  if (STATUS[rec.status] === "None") return "Unknown";
  if (ethers.sha256(uploadedBytes) !== rec.fileHash) return "Mismatched";
  return STATUS[rec.status];
}

async function main() {
  const [admin, issuer] = await ethers.getSigners();
  const reg = await (await ethers.getContractFactory("CredentialRegistry")).deploy(admin.address);
  await reg.addIssuer(issuer.address);

  const pdf = ethers.toUtf8Bytes("synthetic certificate PDF bytes");   // stands in for the finalised PDF
  const certId = ethers.id("550e8400-e29b-41d4-a716-446655440000");     // keccak of the UUID
  await (await reg.connect(issuer).register(certId, ethers.sha256(pdf))).wait();

  console.log("1) after issue    :", await verify(reg, certId, pdf));
  console.log("2) tampered file  :", await verify(reg, certId, ethers.toUtf8Bytes("synthetic certificate PDF bytez")));
  console.log("3) unknown id     :", await verify(reg, ethers.id("never-issued"), pdf));
  await (await reg.connect(issuer).revoke(certId)).wait();
  console.log("4) after revoke   :", await verify(reg, certId, pdf));
}
main().catch((e) => { console.error(e); process.exitCode = 1; });
