# Credential Registry: prototype step 1 (smart contract)

Core flow tested here: issue -> Valid -> tampered file = Mismatched -> unknown id = Unknown -> revoke -> Revoked.

## Run it locally (no wallet, no internet needed after install)
    npm install
    npm test            # 11 tests should pass
    npm run demo        # prints the Valid / Mismatched / Unknown / Revoked flow

## Deploy to Sepolia (test network)
1. Create TWO test-only MetaMask accounts: admin (deployer) and issuer. Never use a real wallet.
2. Get free Sepolia test ETH for the admin account from a faucet.
3. Get a free Sepolia RPC URL from Alchemy or Infura.
4. Copy `.env.example` to `.env` and fill in the three values. Never commit `.env`.
5. Run: `npm run deploy:sepolia`
6. Copy the printed contract address into your backend settings later.

## Files
- contracts/CredentialRegistry.sol: roles (admin, issuer), register, revoke, replace, pause
- test/CredentialRegistry.test.js: access control, duplicates, lifecycle, pause, removed issuer
- scripts/deploy.js: deploys and optionally authorises the issuer
- scripts/demo.js: local end-to-end demo of the core flow
