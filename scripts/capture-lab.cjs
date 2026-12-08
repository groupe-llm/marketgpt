// Full-page screenshots of Market Intelligence and of every Trading Lab tab for every experiment.
// Run through scripts\capture-lab.ps1 (installs playwright-core outside the repo, uses Edge).
const fs = require('fs')
const path = require('path')
const { chromium } = require('playwright-core')

const [base, out] = process.argv.slice(2)
const TABS = {
  overview: "Vue d'ensemble",
  training: 'Entraînement',
  intelligence: 'Qualité des réponses',
  replay: 'Rejouer les décisions',
}

;(async () => {
  fs.mkdirSync(out, { recursive: true })
  const browser = await chromium.launch({ channel: 'msedge' })
  const page = await browser.newPage({ viewport: { width: 1600, height: 1000 } })
  // Running experiments poll every few seconds, so the network never fully idles.
  const settle = async () => {
    await page.waitForLoadState('networkidle', { timeout: 5000 }).catch(() => {})
    await page.waitForTimeout(1500)
  }
  const shot = async (name) => {
    const file = path.join(out, name + '.png')
    await page.screenshot({ path: file, fullPage: true })
    console.log(file)
  }

  await page.goto(base + '/#intelligence')
  await settle()
  await shot('market-intelligence')

  await page.goto(base + '/#lab')
  await settle()
  const select = page.getByLabel('Expérience affichée')
  const options = (await select.count())
    ? await select.locator('option').evaluateAll((o) => o.map((x) => x.value))
    : []
  if (!options.length) console.warn('No experiment in the Trading Lab: run scripts\\sync-server.ps1 first')
  const nav = page.getByRole('navigation', { name: 'Onglets du Trading Lab' })
  for (const id of options) {
    await select.selectOption(id)
    await settle()
    for (const [key, label] of Object.entries(TABS)) {
      await nav.getByRole('button', { name: label, exact: true }).click()
      await settle()
      await shot(`lab-${id.slice(0, 15)}-${key}`)
    }
  }
  await browser.close()
})().catch((e) => {
  console.error(e)
  process.exit(1)
})
