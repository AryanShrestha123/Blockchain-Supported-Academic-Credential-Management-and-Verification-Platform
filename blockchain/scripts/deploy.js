// Usage: npx hardhat run scripts/deploy.js --network sepolia
require("dotenv").config();
const fs = require("fs");
const { ethers, network } = require("hardhat");

async function main() {
  const [deployer] = await ethers.getSigners();
  console.log("Network:", network.name, "| Deployer (admin):", deployer.address);
  const reg = await (await ethers.getContractFactory("CredentialRegistry")).deploy(deployer.address);
  await reg.waitForDeployment();
  const address = await reg.getAddress();
  console.log("CredentialRegistry deployed at:", address);

  const issuer = process.env.ISSUER_ADDRESS;
  if (issuer) {
    const tx = await reg.addIssuer(issuer);
    await tx.wait();
    console.log("Authorised issuer:", issuer);
  } else {
    console.log("ISSUER_ADDRESS not set: add an issuer later with addIssuer(address).");
  }

  fs.mkdirSync("deployments", { recursive: true });
  fs.writeFileSync(`deployments/${network.name}.json`,
    JSON.stringify({ network: network.name, contract: address, admin: deployer.address, issuer: issuer || null }, null, 2));
  console.log(`Saved deployments/${network.name}.json`);
}
main().catch((e) => { console.error(e); process.exitCode = 1; });
