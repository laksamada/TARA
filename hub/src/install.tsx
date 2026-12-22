import { useEffect, useState, type ReactNode } from "react"
import { ArrowSquareOutIcon, CheckCircleIcon, CircleDashedIcon, WarningCircleIcon } from "@phosphor-icons/react"
import { api, type Install, type Project } from "./api"
import { useData } from "./data"
import { afterLoad, EARLY } from "./snippets"
import { Button, can, Copy, ErrorText, Failed, Loading, Notice, Segments, Snippet, toast, useAction, useAuth, useNow, When } from "./ui"
import { ago, host } from "./words"

type Kind = "html" | "react" | "wordpress"

/** The server owns the snippet. Other forms are derived from its attributes, so they can never disagree with it. */
function attributes(snippet: string) {
  const script = new DOMParser().parseFromString(snippet, "text/html").querySelector("script")
  return script ? [...script.attributes].map(item => [item.name, item.value] as const) : []
}
function variants(project: Project) {
  const list = attributes(project.snippet)
  const jsx = list.filter(([name]) => name !== "async" && name !== "defer")
    .map(([name, value]) => `  ${name === "crossorigin" ? "crossOrigin" : name}=${JSON.stringify(value)}`).join("\n")
  const plain = Object.fromEntries(list)
  return {
    next: `import Script from "next/script"\n\n<Script\n${jsx}\n  strategy="afterInteractive"\n/>`,
    react: project.snippet,
    late: afterLoad(list),
    wordpress: `add_action('wp_footer', function () {\n  echo ${php(project.snippet)};\n});`,
    source: plain.src ?? "",
  }
}
const php = (text: string) => "'" + text.replaceAll("\\", "\\\\").replaceAll("'", "\\'") + "'"

export function Snippets({ project }: { project: Project }) {
  const { session } = useAuth()
  const [kind, setKind] = useState<Kind>("html")
  const code = variants(project)
  const message = [
    `Tolong pasang tombol laporan Tara di ${project.name} (${project.origins.join(", ")}).`,
    "", "1. Tempel kode ini di semua halaman, tepat sebelum </body>:", "", project.snippet, "",
    "2. Kalau situs memakai Content-Security-Policy, tambahkan alamat ini ke script-src dan frame-src:", "", session.intake_origin, "",
    "3. Deploy, buka situsnya, lalu klik tombol laporan di pojok halaman sekali supaya Tara mengenalinya.", "",
    "Kode ini bukan rahasia, jadi aman ada di HTML. Saat seseorang mengirim laporan, Tara ikut menerima alamat dan judul halaman, jenis browser, ukuran layar, bahasa, versi situs, pesan error beserta lokasinya di kode, dan alamat permintaan yang gagal. Isi formulir, cookie, dan kata sandi di situs tidak diambil.", "",
    "Error yang terjadi sebelum kode ini selesai dimuat tidak tercatat. Kode tambahan untuk itu, dan kode pengganti untuk situs yang menunggu event load, ada di halaman Pasang di Tara.",
  ].join("\n")
  return (
    <div className="stack">
      <Segments label="Jenis situs" value={kind} onChange={setKind} options={[
        { value: "html", label: "HTML" }, { value: "react", label: "React atau Next" }, { value: "wordpress", label: "WordPress" },
      ]} />
      {kind === "html" && <>
        <p>Tempel tepat sebelum <code>&lt;/body&gt;</code> di semua halaman, lalu terbitkan situsmu.</p>
        <Snippet label="Kode pemasangan" code={project.snippet} />
      </>}
      {kind === "react" && <>
        <p>Next.js: tambahkan di <code>app/layout.tsx</code>, di dalam <code>&lt;body&gt;</code>.</p>
        <Snippet label="Next.js" code={code.next} />
        <p>React dengan Vite atau sejenisnya: tempel di <code>index.html</code>, tepat sebelum <code>&lt;/body&gt;</code>.</p>
        <Snippet label="index.html" code={code.react} />
      </>}
      {kind === "wordpress" && <>
        <p>Tempel di akhir <code>functions.php</code> tema anakmu. Kalau memakai plugin untuk menyisipkan kode, tempel kode dari tab HTML di bagian footer.</p>
        <Snippet label="functions.php" code={code.wordpress} />
      </>}
      <p className="hint">Tara mencatat error sejak kodenya selesai dimuat. Error sebelum itu, misalnya saat halaman baru dibuka, tidak ikut di laporan.</p>
      <details className="extra">
        <summary>Catat juga error saat halaman dibuka</summary>
        <div className="stack">
          <p>Tambahkan kode ini paling awal di <code>&lt;head&gt;</code>, selain kode di atas. Isinya mencatat error JavaScript dan <code>fetch</code> yang gagal sebelum Tara siap. Kalau situsmu memakai Content-Security-Policy, kebijakannya harus mengizinkan script yang ditulis langsung di halaman.{session.kit && " Panel uji hanya menerima kode utama."}</p>
          <Snippet label="Kode tambahan di awal <head>" code={EARLY} />
        </div>
      </details>
      <details className="extra">
        <summary>Situsmu menunggu semua berkas selesai dimuat?</summary>
        <div className="stack">
          <p>Contohnya layar pembuka yang baru hilang setelah event <code>load</code>. Kalau server Tara tidak menjawab, browser menunda event itu dan layar pembukanya ikut tertahan.</p>
          {kind === "react" && <p>Di Next.js, cukup ganti <code>afterInteractive</code> menjadi <code>lazyOnload</code>. Untuk <code>index.html</code>, pakai kode berikut.</p>}
          <p>Pakai kode ini sebagai pengganti tag script biasa. Content-Security-Policy situsmu harus mengizinkannya juga. Tara lalu baru mulai setelah halaman selesai dimuat, jadi lebih banyak error awal yang terlewat tanpa kode tambahan di atas.</p>
          <Snippet label="Kode pengganti" code={code.late} />
        </div>
      </details>
      <div className="actions"><Copy text={message} label="Salin instruksi untuk developer" /></div>
    </div>
  )
}

export function LiveCheck({ project, watch = false }: { project: Project; watch?: boolean }) {
  const { session } = useAuth()
  const install = useData<Install>("install/" + project.id, signal => api.install(project.id, signal), true)
  const [since, setSince] = useState<number | null>(watch ? Date.now() : null)
  const [url, setUrl] = useState("")
  const { busy, error, run } = useAction()
  const add = useAction()
  const now = useNow(since !== null)
  const { data } = install
  const needed = data ? [data.script, data.origin, data.report] : []
  const complete = needed.length > 0 && needed.every(step => step.ok)
  const slow = since !== null && now - since > 60_000 && !complete
  useEffect(() => { if (complete) setSince(null) }, [complete])

  if (!data) return install.error ? <Failed error={install.error} retry={() => void install.refresh()} /> : <Loading rows={4} label="Memeriksa pemasangan" />
  const waiting = since !== null
  const open = () => run(async () => {
    const check = await api.check(project.id)
    setUrl(check.url)
    setSince(Date.now())
    // Browsers may block this window. The link below always works.
    window.open(check.url, "_blank", "noopener")
    await install.refresh()
  })
  const refused = !data.origin.ok || (data.refused && Date.parse(data.refused.at) > Date.parse(data.origin.at ?? "0")) ? data.refused : null
  return (
    <div className="check">
      <ul className="checks" aria-live="polite">
        <Check step={data.script} waiting={waiting && !refused} title="Kode Tara terbaca di situsmu">
          {refused && "Terbaca, tetapi dari alamat yang belum terdaftar."}
        </Check>
        <Check step={data.origin} waiting={waiting} bad={Boolean(refused && !data.origin.ok)} title="Alamat situsnya terdaftar" />
        <Check step={data.report} waiting={waiting} title="Laporan pertama masuk">
          {!data.report.ok && data.origin.ok && "Klik tombol laporan di situsmu dan kirim satu pesan uji."}
        </Check>
        <Check step={data.identity} waiting={false} title="Pelapor dikenali (opsional)">
          {!data.identity.ok && (project.identity_enabled ? "Sudah dinyalakan, belum ada laporan dengan identitas." : "Belum dinyalakan. Pelapor tetap bisa mengirim laporan.")}
        </Check>
      </ul>

      {refused && (
        <Notice tone="wait" title="Ada alamat yang belum terdaftar">
          <p>Kode Tara dibuka dari <code>{refused.origin}</code> <When at={refused.at}>{ago(refused.at)}</When> dan ditolak. Daftarkan hanya kalau itu memang situsmu.</p>
          {!data.script.ok && project.origins[0] && <p>Kalau bukan, pastikan kodenya sudah terbit di <code>{project.origins[0]}</code>.</p>}
          {can(session.role, "owner") && <Button type="button" kind="plain" busy={add.busy} onClick={() => void add.run(async () => {
            await api.addOrigin(project.id, refused.origin)
            await install.refresh()
            toast("Alamat ditambahkan. Muat ulang situsmu.")
          })}>Daftarkan {host(refused.origin)}</Button>}
          <ErrorText>{add.error}</ErrorText>
        </Notice>
      )}
      {slow && !refused && (
        <Notice tone="wait" title="Belum terlihat setelah satu menit">
          <ul className="plain-list">
            {!data.script.ok && <>
              <li>Tombolnya sudah terlihat? Klik sekali supaya Tara mengenalinya.</li>
              <li>Perubahannya mungkin belum terbit. Buka sumber halaman, lalu cari kata "tara".</li>
              <li>Halaman yang terbuka masih versi lama dari cache. Coba muat ulang dengan Ctrl+Shift+R.</li>
              <li>Situsmu memakai Content-Security-Policy. Tambahkan <code>{session.intake_origin}</code> ke <code>script-src</code> dan <code>frame-src</code>.</li>
              <li>Pemblokir iklan menahan kodenya. Coba tanpa pemblokir.</li>
            </>}
            {data.script.ok && !data.origin.ok && <li>Alamat yang kamu buka berbeda dari yang terdaftar. Periksa https, www, dan nomor port.</li>}
            {data.script.ok && data.origin.ok && !data.report.ok && <li>Tombolnya sudah siap. Kirim satu laporan uji dari situsmu untuk menyelesaikan langkah ini.</li>}
          </ul>
        </Notice>
      )}
      {complete && <Notice tone="good" title="Tara sudah terpasang"><p>Laporan dari {project.name} akan masuk ke daftar tiket.</p></Notice>}

      {can(session.role, "owner", "developer") && (
        <div className="actions">
          <Button type="button" kind={complete ? "plain" : "main"} busy={busy} icon={<ArrowSquareOutIcon aria-hidden="true" />} onClick={() => void open()}>Buka situs dan periksa</Button>
          {url && <a href={url} target="_blank" rel="noreferrer noopener" className="button quiet">Tab baru tidak terbuka? Klik di sini</a>}
        </div>
      )}
      <ErrorText>{error}</ErrorText>
      <p className="hint">Status ini diperbarui sendiri. {data.checked_at && <>Pemeriksaan terakhir <When at={data.checked_at}>{ago(data.checked_at)}</When>.</>}</p>
    </div>
  )
}

function Check({ step, title, waiting, bad, children }: { step: { ok: boolean; at: string | null }; title: string; waiting: boolean; bad?: boolean; children?: ReactNode }) {
  return (
    <li className={step.ok ? "good" : bad ? "bad" : ""}>
      {step.ok ? <CheckCircleIcon weight="fill" aria-hidden="true" /> : bad ? <WarningCircleIcon weight="fill" aria-hidden="true" />
        : waiting ? <span className="spinner" aria-hidden="true" /> : <CircleDashedIcon aria-hidden="true" />}
      <div><strong>{title}</strong>
        <p>{step.ok ? <>Ya{step.at && <>, <When at={step.at}>{ago(step.at)}</When></>}</> : children || (bad ? "Ditolak" : waiting ? "Menunggu" : "Belum")}</p>
      </div>
    </li>
  )
}
