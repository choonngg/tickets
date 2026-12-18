package com.project.ticket.domain.queue.service;

import com.project.ticket.domain.concert.entity.Concert;
import com.project.ticket.domain.concert.entity.Concert.SaleSchedule;
import com.project.ticket.domain.concert.entity.ConcertStatus;
import com.project.ticket.domain.concert.repository.ConcertRepository;
import com.project.ticket.domain.queue.dto.QueueEntryResponse;
import com.project.ticket.domain.queue.dto.QueueStatusResponse;
import com.project.ticket.domain.user.repository.UserRepository;
import com.project.ticket.global.exception.BusinessException;
import com.project.ticket.global.exception.ErrorCode;
import com.project.ticket.infra.queue.QueueRedisRepository;
import com.project.ticket.infra.queue.QueueRedisRepository.State;
import java.time.Clock;
import java.util.concurrent.ConcurrentHashMap;
import org.springframework.stereotype.Service;

@Service
public class QueueService {
    private final QueueRedisRepository queue;
    private final ConcertRepository concerts;
    private final UserRepository users;
    private final EntryTokenProvider tokens;
    private final Clock clock;
    // 공연 수정·취소(cancelledAt 설정) 기능이 생기면 해당 공연의 캐시를 무효화해야 한다.
    private final ConcurrentHashMap<Long, SaleSchedule> saleSchedules = new ConcurrentHashMap<>();

    public QueueService(QueueRedisRepository queue, ConcertRepository concerts, UserRepository users,
            EntryTokenProvider tokens, Clock clock) {
        this.queue = queue;
        this.concerts = concerts;
        this.users = users;
        this.tokens = tokens;
        this.clock = clock;
    }

    // 탈퇴 확인은 입장·취소·구매에서 한다(2026-12-16, 등록 커넥션 대기 감소). 탈퇴 시 세션 revoke로 허용 창은 기존 AT 최대 15분.
    public QueueStatusResponse register(long concertId, long userId) {
        var schedule = saleSchedules.computeIfAbsent(concertId, id -> concerts.findById(id)
                .map(Concert::saleSchedule)
                .orElseThrow(() -> new BusinessException(ErrorCode.CONCERT_NOT_FOUND)));
        if (schedule.statusAt(clock.instant()) != ConcertStatus.ON_SALE) {
            throw new BusinessException(ErrorCode.CONCERT_NOT_ON_SALE);
        }
        return QueueStatusResponse.from(concertId, queue.register(concertId, userId), clock.instant());
    }

    public QueueStatusResponse status(long concertId, long userId) {
        return QueueStatusResponse.from(concertId, queue.status(concertId, userId), clock.instant());
    }

    public QueueEntryResponse enter(long concertId, long userId) {
        requireUser(userId);
        requireConcert(concertId);
        var result = queue.enter(concertId, userId);
        if (result.state() == State.EXPIRED) throw new BusinessException(ErrorCode.QUEUE_ADMISSION_EXPIRED);
        if (result.state() != State.ACTIVE) throw new BusinessException(ErrorCode.QUEUE_NOT_ADMITTED);
        // Mint on every successful call, including ACTIVE retries, using the unchanged Lua score.
        return new QueueEntryResponse(concertId, State.ACTIVE,
                tokens.issue(concertId, userId, result.expiresAt(), result.admissionId()), result.expiresAt(), clock.instant());
    }

    public void cancel(long concertId, long userId) {
        requireUser(userId);
        requireConcert(concertId);
        queue.cancel(concertId, userId);
    }

    private void requireUser(long userId) {
        users.findById(userId).filter(user -> user.getDeletedAt() == null)
                .orElseThrow(() -> new BusinessException(ErrorCode.USER_NOT_FOUND));
    }

    private void requireConcert(long concertId) {
        if (!concerts.existsById(concertId)) throw new BusinessException(ErrorCode.CONCERT_NOT_FOUND);
    }
}
