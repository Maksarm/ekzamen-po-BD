"""R1-R3 database checks. SQL operations are kept separate from assertions."""
import sqlite3
from pathlib import Path

HERE = Path(__file__).resolve().parent

BOOK = """INSERT INTO rentals(id, client_id, locker_id, start_date, end_date)
    SELECT ?, ?, ?, ?, ? WHERE NOT EXISTS (
        SELECT 1 FROM rentals WHERE locker_id=? AND status='active'
          AND ? <= end_date AND start_date <= ?
    ) RETURNING id, client_id, locker_id, start_date, end_date, status"""

RENTAL_RESULT = """SELECT id, client_id, locker_id, start_date, end_date, status
    FROM rentals WHERE id=?"""

EXTEND = """UPDATE rentals SET end_date=? WHERE id=? AND status='active'
    AND NOT EXISTS (SELECT 1 FROM rentals AS other
        WHERE other.locker_id=rentals.locker_id AND other.id<>rentals.id
          AND other.status='active' AND ?<=other.end_date AND other.start_date<=?)
    RETURNING id"""

OFFER_NEXT = """UPDATE waitlist SET status='offered', locker_id=?
    WHERE id=(SELECT w.id FROM waitlist AS w JOIN lockers AS l ON l.id=?
        WHERE w.status='waiting' AND l.size_m2>=w.min_size_m2
          AND w.requested_start=? AND w.requested_end=?
          AND NOT EXISTS (SELECT 1 FROM rentals AS r
              WHERE r.locker_id=l.id AND r.status='active'
                AND w.requested_start<=r.end_date AND r.start_date<=w.requested_end)
          AND NOT EXISTS (SELECT 1 FROM waitlist AS held
              WHERE held.locker_id=l.id AND held.status IN ('offered','accepted')
                AND held.id<>w.id
                AND w.requested_start<=held.requested_end
                AND held.requested_start<=w.requested_end)
        ORDER BY w.created_at,w.id LIMIT 1)
    RETURNING id,client_id"""


def print_rows(title, header, rows):
    print(f"\n{title}")
    print(" | ".join(header))
    for row in rows:
        print(" | ".join(str(value) for value in row))


def snapshot(db):
    state = {}
    tables = db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()
    for (table,) in tables:
        columns = [row[1] for row in db.execute(f'PRAGMA table_info("{table}")')]
        if columns:
            quoted = ", ".join('"' + column + '"' for column in columns)
            state[table] = (columns, db.execute(f'SELECT {quoted} FROM "{table}" ORDER BY rowid').fetchall())
    return state


def check_preserved(db, before):
    for table, (columns, rows) in before.items():
        quoted = ", ".join('"' + column + '"' for column in columns)
        after = db.execute(f'SELECT {quoted} FROM "{table}" ORDER BY rowid').fetchall()
        if after != rows:
            raise AssertionError(f"Миграция изменила прежние данные таблицы {table}")


def r1(db):
    print("\nR1: аренда кладовок")
    db.executemany("INSERT INTO clients(id,full_name,phone) VALUES(?,?,?)", [
        (1,"Анна Смирнова","+70000000001"),(2,"Илья Петров","+70000000002"),(3,"Мария Орлова","+70000000003")])
    db.executemany("INSERT INTO lockers(id,code,size_m2) VALUES(?,?,?)", [(101,"A-101",3),(102,"A-102",5),(103,"A-103",3)])
    first = db.execute(BOOK,(1001,1,101,"2026-06-01","2026-07-01",101,"2026-06-01","2026-07-01")).fetchone()
    if first is None: raise AssertionError("Первая аренда не создана")
    print("OK: создана аренда", tuple(db.execute(RENTAL_RESULT, (first[0],)).fetchone()))
    overlap = db.execute(BOOK,(1002,2,101,"2026-06-20","2026-07-10",101,"2026-06-20","2026-07-10")).fetchone()
    if overlap is not None: raise AssertionError("Пересекающаяся аренда прошла")
    print("OK: пересечение отклонено для кладовки 101, период 2026-06-20—2026-07-10")
    same_day = db.execute(BOOK,(1002,2,101,"2026-07-01","2026-08-01",101,"2026-07-01","2026-08-01")).fetchone()
    if same_day is not None: raise AssertionError("Аренда началась в день окончания предыдущей")
    next_day = db.execute(BOOK,(1002,2,101,"2026-07-02","2026-08-01",101,"2026-07-02","2026-08-01")).fetchone()
    if next_day is None: raise AssertionError("Аренда на следующий день не прошла")
    other = db.execute(BOOK,(1003,2,102,"2026-06-20","2026-07-10",102,"2026-06-20","2026-07-10")).fetchone()
    if other is None: raise AssertionError("Другая кладовка не прошла")
    print("OK: начало в день окончания отклонено; начало на следующий день разрешено")
    print("OK: другая кладовка принята")
    print("\nСоседние аренды одной кладовки:")
    for row in db.execute("""SELECT id, client_id, locker_id, start_date, end_date
                             FROM rentals WHERE locker_id=101 ORDER BY start_date"""):
        print(" | ".join(str(value) for value in row))

    print("\nРезультат SELECT по арендам:")
    print("id | client_id | locker_id | start_date | end_date | status")
    for row in db.execute("""SELECT id, client_id, locker_id, start_date, end_date, status
                             FROM rentals ORDER BY id"""):
        print(" | ".join(str(value) for value in row))


def r2(db):
    print("\nR2: продление и доступ")
    db.execute("INSERT INTO rentals(id,client_id,locker_id,start_date,end_date) VALUES(1004,3,101,'2026-08-15','2026-08-31')")
    if db.execute(EXTEND,("2026-08-20",1002,"2026-07-02","2026-08-20")).fetchone() is not None:
        raise AssertionError("Продление с пересечением прошло")
    if db.execute(EXTEND,("2026-08-10",1002,"2026-07-02","2026-08-10")).fetchone() is None:
        raise AssertionError("Свободное продление не прошло")
    if db.execute("SELECT end_date FROM rentals WHERE id=1002").fetchone()[0] != "2026-08-10":
        raise AssertionError("Новая дата окончания не сохранилась")
    print("OK: аренда 1002 продлена до 2026-08-10; пересечение по дате отклонено")
    db.execute("INSERT INTO access_people(id,full_name,phone) VALUES(1,'Олег Смирнов','+70000000004')")
    db.execute("INSERT INTO access_people(id,full_name,phone) VALUES(2,'Ирина Смирнова','+70000000005')")
    db.execute("INSERT INTO access_grants(rental_id,person_id) VALUES(1001,1)")
    db.execute("INSERT INTO access_grants(rental_id,person_id) VALUES(1002,1)")
    one_person = db.execute("SELECT rental_id,person_id,status FROM access_grants WHERE person_id=1 ORDER BY rental_id").fetchall()
    if one_person != [(1001,1,"allowed"),(1002,1,"allowed")]:
        raise AssertionError(f"Не получилось добавить человека к двум арендам: {one_person}")
    print_rows("Один человек в двух арендах", ["rental_id", "person_id", "status"], one_person)
    db.execute("INSERT INTO access_grants(rental_id,person_id) VALUES(1001,2)")
    two_people = db.execute("SELECT rental_id,person_id,status FROM access_grants WHERE rental_id=1001 ORDER BY person_id").fetchall()
    if two_people != [(1001,1,"allowed"),(1001,2,"allowed")]:
        raise AssertionError(f"Не получилось добавить двух людей к аренде: {two_people}")
    print_rows("Два человека в одной аренде", ["rental_id", "person_id", "status"], two_people)
    try:
        db.execute("INSERT INTO access_grants(rental_id,person_id) VALUES(1001,1)")
        raise AssertionError("Повторная пара аренда-человек прошла")
    except sqlite3.IntegrityError as error:
        print(f"OK: повтор (1001, 1) отклонён: {error}")
    db.execute("UPDATE access_grants SET status='denied' WHERE rental_id=1001 AND person_id=1")
    grants=db.execute("SELECT rental_id,person_id,status FROM access_grants ORDER BY rental_id,person_id").fetchall()
    expected=[(1001,1,"denied"),(1001,2,"allowed"),(1002,1,"allowed")]
    if grants != expected:
        raise AssertionError(f"Неверный состав доступов: {grants}")
    print_rows("Состояние после трёх проверок", ["rental_id", "person_id", "status"], grants)


def race(a,b,locker,cancel_first=False):
    a.execute("BEGIN IMMEDIATE")
    offered=a.execute(OFFER_NEXT,(locker,locker,"2026-09-01","2026-10-01")).fetchone()
    if offered != (11,2):
        a.rollback()
        raise AssertionError(f"OFFER_NEXT выбрал не первую заявку: {offered}")
    first=offered[0]
    client=offered[1]
    try:
        b.execute("BEGIN IMMEDIATE")
    except sqlite3.OperationalError as error:
        if "locked" not in str(error): a.rollback(); raise
    else:
        a.rollback(); b.rollback(); raise AssertionError("Второй писатель не заблокирован")
    if cancel_first:
        a.rollback()
        b.execute("BEGIN IMMEDIATE")
        retry=b.execute(OFFER_NEXT,(locker,locker,"2026-09-01","2026-10-01")).fetchone()
        if retry is None or retry[0] != first:
            b.rollback()
            raise AssertionError("После отката очередь не повторилась")
        client = retry[1]
        b.commit()
        print("OK: после ROLLBACK предложение успешно обработано повторно")
        return first
    a.commit()
    b.execute("BEGIN IMMEDIATE")
    retry=b.execute(OFFER_NEXT,(locker,locker,"2026-09-01","2026-10-01")).fetchone()
    if retry is not None:
        b.rollback()
        raise AssertionError("Кладовка назначена повторно")
    b.rollback()
    print("OK: после COMMIT второй обработчик не предложил уже закреплённую кладовку")
    return first


def r3(db, path):
    print("\nR3: очередь по размеру, датам и порядку")
    db.execute("INSERT INTO rentals(id,client_id,locker_id,start_date,end_date) VALUES(1005,1,103,'2026-08-01','2026-08-31')")
    db.execute("INSERT INTO rentals(id,client_id,locker_id,start_date,end_date) VALUES(1006,1,101,'2026-09-15','2026-10-01')")
    db.execute("INSERT INTO rentals(id,client_id,locker_id,start_date,end_date) VALUES(1007,1,102,'2026-09-15','2026-10-01')")
    db.execute("INSERT INTO waitlist(id,client_id,min_size_m2,requested_start,requested_end,created_at) VALUES(11,2,3,'2026-09-01','2026-10-01','2026-08-01 09:00:00')")
    db.execute("INSERT INTO waitlist(id,client_id,min_size_m2,requested_start,requested_end,created_at) VALUES(12,3,3,'2026-09-01','2026-10-01','2026-08-01 09:00:00')")
    db.execute("INSERT INTO waitlist(id,client_id,min_size_m2,requested_start,requested_end,created_at) VALUES(13,2,3,'2026-10-01','2026-11-01','2026-08-01 09:01:00')")
    eligible=db.execute("""SELECT w.id FROM waitlist w JOIN lockers l ON l.id=103
        WHERE w.status='waiting' AND l.size_m2>=w.min_size_m2
          AND w.requested_start='2026-09-01' AND w.requested_end='2026-10-01'
          AND NOT EXISTS(SELECT 1 FROM rentals r WHERE r.locker_id=l.id AND r.status='active'
            AND w.requested_start<=r.end_date AND r.start_date<=w.requested_end)
        ORDER BY w.created_at,w.id""").fetchall()
    if eligible != [(11,), (12,)]:
        raise AssertionError(f"Не исключены занятые периоды или нарушен порядок: {eligible}")
    blocked = db.execute(OFFER_NEXT,(101,101,"2026-09-01","2026-10-01")).fetchone()
    if blocked is not None:
        raise AssertionError("Кладовка занята часть запрошенного периода")
    print("Первый случай — SELECT результата предложения:")
    print_rows("Первый случай: назначений нет", ["id", "client_id"],
        db.execute("SELECT id,client_id FROM waitlist WHERE status='offered' AND locker_id=101 AND requested_start='2026-09-01' AND requested_end='2026-10-01'").fetchall())

    # На этом периоде кладовка 103 свободна; проверяем выдачу первой подходящей заявки.
    accepted = db.execute(OFFER_NEXT,(103,103,"2026-09-01","2026-10-01")).fetchone()
    if accepted != (11,2):
        raise AssertionError(f"Ожидалось предложение заявке 11 клиента 2, получено {accepted}")
    if db.execute(OFFER_NEXT,(103,103,"2026-09-01","2026-10-01")).fetchone() is not None:
        raise AssertionError("Одна кладовка предложена двум заявкам на пересекающийся период")
    print("Второй случай — SELECT состояния после предложения:")
    print_rows("Второй случай: состояние очереди",
        ["id", "client_id", "min_size_m2", "requested_start", "requested_end", "status", "locker_id"],
        db.execute("SELECT id,client_id,min_size_m2,requested_start,requested_end,status,locker_id FROM waitlist WHERE id IN (11,12) ORDER BY id").fetchall())
    print("OK: первая по времени и ID заявка получила предложение")
    # Проверяем COMMIT и ROLLBACK тем же запросом OFFER_NEXT.
    for rollback in (False, True):
        db.execute("DELETE FROM rentals WHERE start_date='2026-09-15'")
        db.execute("DELETE FROM rentals WHERE start_date='2026-09-01'")
        db.execute("UPDATE waitlist SET status='waiting',locker_id=NULL")
        other=sqlite3.connect(path,isolation_level=None,timeout=0)
        other.execute("PRAGMA foreign_keys=ON")
        try:
            winner=race(db,other,101,rollback)
        finally:
            other.close()
        if winner != 11:
            raise AssertionError("OFFER_NEXT выбрал не первую заявку после блокировки")
        print(f"OK: сценарий {'ROLLBACK' if rollback else 'COMMIT'}; заявка {winner}")
    db.execute("DELETE FROM rentals WHERE start_date='2026-09-01'")
    print_rows("Итог очереди", ["id", "client_id", "status", "locker_id"],
        db.execute("SELECT id,client_id,status,locker_id FROM waitlist ORDER BY id").fetchall())


def main():
    path=HERE/"demo.sqlite"; path.unlink(missing_ok=True)
    db=sqlite3.connect(path,isolation_level=None,timeout=0); db.execute("PRAGMA foreign_keys=ON")
    try:
        db.executescript((HERE/"migrations/r1.sql").read_text(encoding="utf-8-sig"))
        r1(db)
        before = snapshot(db)
        db.executescript((HERE/"migrations/r2.sql").read_text(encoding="utf-8-sig"))
        check_preserved(db, before)
        r2(db)
        before = snapshot(db)
        db.executescript((HERE/"migrations/r3.sql").read_text(encoding="utf-8-sig"))
        check_preserved(db, before)
        r3(db,path)
    finally:
        db.close(); path.unlink(missing_ok=True)
    print("\nВсе проверки пройдены; временная база удалена.")


if __name__=="__main__": main()

