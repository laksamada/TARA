import { useState } from "react"
import { UserPlusIcon } from "@phosphor-icons/react"
import { api, type Member, type ProjectSummary, type Role } from "./api"
import { useData } from "./data"
import { Button, can, Dialog, ErrorText, Failed, Loading, Notice, Old, Snippet, Tag, toast, useAction, useAuth } from "./ui"
import { initials, moment, ROLE, ROLE_CAN } from "./words"

type Open = { kind: "invite" } | { kind: "edit" | "reset" | "remove"; member: Member }

export function TeamPage({ projects }: { projects: ProjectSummary[] }) {
  const { session } = useAuth()
  const owner = can(session.role, "owner")
  const team = useData("team", api.team)
  const [open, setOpen] = useState<Open | null>(null)
  const revoke = useAction()
  const scope = (ids: string[] | null) => ids === null ? "Semua situs"
    : ids.map(id => projects.find(project => project.id === id)?.name).filter(Boolean).join(", ") || "Belum ada situs"
  const { data } = team
  const close = () => setOpen(null)
  return (
    <div className="page narrow">
      <header className="page-head split"><h1>Tim</h1>
        {owner && <Button type="button" icon={<UserPlusIcon aria-hidden="true" />} onClick={() => setOpen({ kind: "invite" })}>Undang anggota</Button>}
      </header>
      {team.loading && <Loading rows={4} label="Memuat tim" />}
      {!data && team.error && <Failed error={team.error} retry={() => void team.refresh()} />}
      {data && <>
        <Old error={team.error} />
        <ul className="people">
          {data.members.map(member => (
            <li key={member.id}>
              <span className="monogram" aria-hidden="true">{initials(member.name)}</span>
              <div><strong>{member.name}</strong>{member.you && <Tag>Kamu</Tag>}<span>{member.email}</span></div>
              <div><strong>{ROLE[member.role]}</strong><span>{scope(member.projects)}</span></div>
              {owner && !member.you && (
                <div className="actions">
                  <Button type="button" kind="quiet" onClick={() => setOpen({ kind: "edit", member })}>Ubah akses<span className="visually-hidden"> {member.name}</span></Button>
                  <Button type="button" kind="quiet" onClick={() => setOpen({ kind: "reset", member })}>Reset kata sandi<span className="visually-hidden"> {member.name}</span></Button>
                  <Button type="button" kind="quiet" onClick={() => setOpen({ kind: "remove", member })}>Keluarkan<span className="visually-hidden"> {member.name}</span></Button>
                </div>
              )}
            </li>
          ))}
        </ul>
        {owner && Boolean(data.invites?.length) && (
          <section aria-labelledby="undangan" className="block"><h2 id="undangan">Undangan yang belum dipakai</h2>
            <ul className="lines">
              {data.invites!.map(invite => (
                <li key={invite.id}><span><strong>{ROLE[invite.role]}</strong>, {scope(invite.projects)}. Berlaku sampai {moment(invite.expires_at)}</span>
                  <Button type="button" kind="quiet" onClick={() => void revoke.run(async () => { await api.revokeInvite(invite.id); await team.refresh(); toast("Undangan dibatalkan") })}>Batalkan</Button></li>
              ))}
            </ul>
            <ErrorText>{revoke.error}</ErrorText>
          </section>
        )}
      </>}
      {open?.kind === "invite" && <InviteDialog projects={projects} close={close} done={team.refresh} />}
      {open?.kind === "edit" && <EditDialog member={open.member} projects={projects} close={close} done={team.refresh} />}
      {open?.kind === "reset" && <ResetDialog member={open.member} close={close} />}
      {open?.kind === "remove" && <RemoveDialog member={open.member} org={session.org.name} close={close} done={team.refresh} />}
    </div>
  )
}

function Access({ role, setRole, sites, setSites, projects }: {
  role: Role; setRole: (role: Role) => void; sites: string[] | null; setSites: (sites: string[] | null) => void; projects: ProjectSummary[]
}) {
  return (
    <>
      <fieldset className="choices"><legend>Peran</legend>
        {(Object.keys(ROLE) as Role[]).map(value => (
          <label key={value}><input type="radio" name="peran" checked={role === value} onChange={() => setRole(value)} />
            <span><strong>{ROLE[value]}</strong><small>{ROLE_CAN[value]}</small></span></label>
        ))}
      </fieldset>
      {role !== "owner" && (
        <fieldset className="choices"><legend>Situs yang bisa dilihat</legend>
          <label><input type="radio" name="situs" checked={sites === null} onChange={() => setSites(null)} /><span><strong>Semua situs</strong><small>Termasuk yang ditambahkan nanti</small></span></label>
          <label><input type="radio" name="situs" checked={sites !== null} onChange={() => setSites([])} /><span><strong>Pilih situs</strong></span></label>
          {sites !== null && <div className="checklist">{projects.map(project => (
            <label key={project.id}><input type="checkbox" checked={sites.includes(project.id)}
              onChange={event => setSites(event.target.checked ? [...sites, project.id] : sites.filter(id => id !== project.id))} /><span>{project.name}</span></label>
          ))}</div>}
        </fieldset>
      )}
    </>
  )
}

function InviteDialog({ projects, close, done }: { projects: ProjectSummary[]; close: () => void; done: () => Promise<void> }) {
  const [role, setRole] = useState<Role>("it")
  const [sites, setSites] = useState<string[] | null>(null)
  const [made, setMade] = useState<{ url: string; expires_at: string } | null>(null)
  const { busy, error, run } = useAction()
  if (made) {
    return (
      <Dialog title="Kirim tautan ini" onClose={close}>
        <div className="stack">
          <p>Tara tidak mengirim email. Kirim tautannya langsung ke orangnya lewat saluran yang kamu percaya. Hanya bisa dipakai sekali, sampai {moment(made.expires_at)}.</p>
          <Snippet label="Tautan undangan" code={made.url} />
          <div className="actions"><Button type="button" onClick={close}>Selesai</Button></div>
        </div>
      </Dialog>
    )
  }
  return (
    <Dialog title="Undang anggota" onClose={close}>
      <form className="stack" onSubmit={event => {
        event.preventDefault()
        void run(async () => { setMade(await api.inviteMember(role, role === "owner" ? null : sites)); await done() })
      }}>
        <Access role={role} setRole={setRole} sites={sites} setSites={setSites} projects={projects} />
        <ErrorText>{error}</ErrorText>
        <div className="actions"><Button type="submit" busy={busy} disabled={role !== "owner" && sites?.length === 0}>Buat tautan undangan</Button><Button type="button" kind="quiet" onClick={close}>Batal</Button></div>
      </form>
    </Dialog>
  )
}

function EditDialog({ member, projects, close, done }: { member: Member; projects: ProjectSummary[]; close: () => void; done: () => Promise<void> }) {
  const [role, setRole] = useState(member.role)
  const [sites, setSites] = useState(member.projects)
  const { busy, error, run } = useAction()
  return (
    <Dialog title={"Akses " + member.name} onClose={close}>
      <form className="stack" onSubmit={event => {
        event.preventDefault()
        void run(async () => { await api.changeMember(member.id, { role, projects: role === "owner" ? null : sites }); close(); await done(); toast("Akses diubah") })
      }}>
        <Access role={role} setRole={setRole} sites={sites} setSites={setSites} projects={projects} />
        <ErrorText>{error}</ErrorText>
        <div className="actions"><Button type="submit" busy={busy} disabled={role !== "owner" && sites?.length === 0}>Simpan akses</Button><Button type="button" kind="quiet" onClick={close}>Batal</Button></div>
      </form>
    </Dialog>
  )
}

function ResetDialog({ member, close }: { member: Member; close: () => void }) {
  const [made, setMade] = useState<{ url: string; expires_at: string } | null>(null)
  const { busy, error, run } = useAction()
  return (
    <Dialog title={"Reset kata sandi " + member.name} onClose={close}>
      <div className="stack">
        {made
          ? <><Notice tone="wait"><p>Siapa pun yang memegang tautan ini bisa masuk sebagai {member.name}. Kirim hanya ke orangnya. Berlaku sampai {moment(made.expires_at)}.</p></Notice><Snippet label="Tautan reset" code={made.url} /></>
          : <p>Tara membuat tautan sekali pakai untuk {member.email}. Pastikan permintaan ini benar dari orangnya.</p>}
        <ErrorText>{error}</ErrorText>
        <div className="actions">
          {made ? <Button type="button" onClick={close}>Selesai</Button>
            : <><Button type="button" busy={busy} onClick={() => void run(async () => setMade(await api.resetMember(member.id)))}>Buat tautan reset</Button><Button type="button" kind="quiet" onClick={close}>Batal</Button></>}
        </div>
      </div>
    </Dialog>
  )
}

function RemoveDialog({ member, org, close, done }: { member: Member; org: string; close: () => void; done: () => Promise<void> }) {
  const { busy, error, run } = useAction()
  return (
    <Dialog title={"Keluarkan " + member.name + "?"} onClose={close}>
      <div className="stack">
        <p>{member.name} langsung keluar dari {org} dan tidak bisa membuka tiketnya lagi. Balasan dan catatannya tetap tersimpan.</p>
        <ErrorText>{error}</ErrorText>
        <div className="actions">
          <Button type="button" kind="danger" busy={busy} onClick={() => void run(async () => { await api.removeMember(member.id); close(); await done(); toast(member.name + " dikeluarkan") })}>Keluarkan dari tim</Button>
          <Button type="button" kind="quiet" onClick={close}>Batal</Button>
        </div>
      </div>
    </Dialog>
  )
}
