package com.kryukow.hotelbooking.repository;

import com.kryukow.hotelbooking.model.StatisticEvent;
import org.springframework.data.mongodb.repository.MongoRepository;

public interface StatisticEventRepository extends MongoRepository<StatisticEvent, String> {
}
