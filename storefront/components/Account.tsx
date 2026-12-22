import Image from "next/image"
import { useState, type FormEvent } from "react"
import { ArrowRightIcon, CaretRightIcon, EyeIcon, EyeSlashIcon } from "@phosphor-icons/react"
import { explain } from "@/lib/api"
import { useShop } from "@/lib/shop"
import { ErrorText, Trail } from "./Shared"

export function SignIn() {
  const { update, busy, route } = useShop()
  const [register, setRegister] = useState(false)
  const [visible, setVisible] = useState(false)
  const [error, setError] = useState("")
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError("")
    const form = new FormData(event.currentTarget)
    try {
      await update(register ? "register" : "login", Object.fromEntries(form))
    } catch (error) {
      setError(explain(error))
    }
  }
  return (
    <section className="auth">
      <div className="auth-inner">
        <form onSubmit={submit}>
          <h1>{register ? "Buat akun" : "Masuk ke Sela"}</h1>
          <p className="muted">{route.page === "checkout" ? "Lanjutkan pesananmu dengan akun Sela. Isi keranjang tetap tersimpan."
            : route.page === "orders" || route.page === "order" ? "Gunakan akun yang kamu pakai untuk memesan."
            : "Simpan pilihanmu dan cek perkembangan pesanan."}</p>
          {register && <label>Nama lengkap<input name="name" autoComplete="name" minLength={2} maxLength={80} required /></label>}
          <label>Email<input name="email" type="email" autoComplete="email" maxLength={254} required /></label>
          <div>
            <label htmlFor="password">Kata sandi</label>
            <div className="password">
              <input id="password" name="password" type={visible ? "text" : "password"}
                minLength={10} maxLength={128} autoComplete={register ? "new-password" : "current-password"} required />
              <button type="button" className="icon-button" aria-label={visible ? "Sembunyikan kata sandi" : "Tampilkan kata sandi"}
                onClick={() => setVisible(!visible)}>{visible ? <EyeSlashIcon /> : <EyeIcon />}</button>
            </div>
            {register && <p className="small muted">Gunakan setidaknya 10 karakter.</p>}
          </div>
          <ErrorText message={error} />
          <button className="button accent" data-testid="auth-submit" disabled={busy} type="submit">
            {busy ? "Sebentar…" : register ? "Daftar" : "Masuk"} <ArrowRightIcon />
          </button>
          <p className="small">{register ? "Sudah punya akun?" : "Belum punya akun?"}{" "}
            <button type="button" className="link" data-testid="auth-toggle" disabled={busy}
              onClick={() => { setRegister(!register); setVisible(false); setError("") }}>
              {register ? "Masuk" : "Daftar"}
            </button>
          </p>
        </form>
      </div>
      <Image src="/images/studio.webp" alt="" width={1080} height={760} />
    </section>
  )
}

export function Account() {
  const { state, update, open, busy, notify } = useShop()
  const [error, setError] = useState("")
  async function logout() {
    try {
      await update("logout", {})
      window.location.hash = "beranda"
      notify("Kamu sudah keluar dari akun Sela.")
    } catch (error) {
      setError(explain(error))
    }
  }
  return (
    <section className="wrap content account">
      <Trail current="Akun saya" />
      <h1>Akun saya</h1>
      <div className="account-body">
        <div>
          <h2>{state.user?.name}</h2>
          <p className="muted">{state.user?.email}</p>
          <button className="link" data-testid="logout" onClick={logout} disabled={busy}>Keluar dari akun</button>
          <ErrorText message={error} />
        </div>
        <nav aria-label="Akun">
          <a href="#pesanan" data-testid="orders">Pesanan saya <CaretRightIcon /></a>
          <a href="#favorit">Favorit <CaretRightIcon /></a>
          <button onClick={() => open("help")}>Laporan kendala situs <CaretRightIcon /></button>
        </nav>
      </div>
    </section>
  )
}
